// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

//! 跨进程文件锁: 整文件、共享 / 排它、阻塞 / 非阻塞。
//!
//! 平台差异交给标准库: Windows 上是 `LockFileEx`(整文件范围), POSIX 上是 `flock`,
//! 两者都是整文件劝告锁。同进程内按路径登记持有者, 冲突直接失败——Windows 的
//! 字节范围锁按进程记账, 同一进程换个句柄再锁不会失败, 不登记就会让第二个写者
//! 自己放行自己。

use std::collections::{HashMap, HashSet};
use std::fs::{File, OpenOptions, TryLockError};
use std::path::{Path, PathBuf};
use std::sync::{Mutex, MutexGuard, OnceLock};

use crate::wal::errors::{Result, WalError};

/// 持有一把文件锁的句柄; 析构即释放, 重复释放无副作用。
pub struct FileLock {
    file: Option<File>,
    key: PathBuf,
    shared: bool,
}

impl FileLock {
    /// 是否仍持有锁。
    pub fn is_open(&self) -> bool {
        self.file.is_some()
    }

    /// 释放锁并关闭句柄。
    pub fn release(&mut self) {
        let Some(file) = self.file.take() else {
            return;
        };
        let _ = file.unlock();
        drop(file);
        drop_registry(&self.key, self.shared);
    }
}

impl Drop for FileLock {
    fn drop(&mut self) {
        self.release();
    }
}

/// 取整文件锁。
///
/// # 参数
/// - `path`: 锁文件路径; 不存在时创建
/// - `shared`: `true` 取共享锁(读者), `false` 取排它锁(写者)
/// - `blocking`: 是否等待; 仅约束跨进程锁, 同进程冲突直接失败
///
/// # 错误
/// 同进程或跨进程已有冲突的锁返回 [`WalError::State`]; 锁文件打不开返回
/// [`WalError::Io`]。
pub fn acquire(path: &Path, shared: bool, blocking: bool) -> Result<FileLock> {
    let key = std::path::absolute(path)?;
    reserve(&key, shared)?;
    match open_and_lock(path, shared, blocking) {
        Ok(file) => Ok(FileLock {
            file: Some(file),
            key,
            shared,
        }),
        Err(error) => {
            drop_registry(&key, shared);
            Err(error)
        }
    }
}

fn open_and_lock(path: &Path, shared: bool, blocking: bool) -> Result<File> {
    let file = OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(path)?;
    if blocking {
        let outcome = if shared {
            file.lock_shared()
        } else {
            file.lock()
        };
        outcome.map_err(WalError::from)?;
    } else if shared {
        file.try_lock_shared().map_err(blocked_reader)?;
    } else {
        file.try_lock().map_err(blocked_writer)?;
    }
    Ok(file)
}

fn blocked_reader(error: TryLockError) -> WalError {
    match error {
        TryLockError::WouldBlock => WalError::State(String::from("库正在被写入")),
        TryLockError::Error(error) => WalError::Io(error),
    }
}

fn blocked_writer(error: TryLockError) -> WalError {
    match error {
        TryLockError::WouldBlock => WalError::State(String::from("库已被其他写者占用")),
        TryLockError::Error(error) => WalError::Io(error),
    }
}

#[derive(Default)]
struct Registry {
    writers: HashSet<PathBuf>,
    readers: HashMap<PathBuf, usize>,
}

fn registry() -> MutexGuard<'static, Registry> {
    static REGISTRY: OnceLock<Mutex<Registry>> = OnceLock::new();
    REGISTRY
        .get_or_init(|| Mutex::new(Registry::default()))
        .lock()
        .expect("锁登记表")
}

fn reserve(key: &Path, shared: bool) -> Result<()> {
    let mut registry = registry();
    if shared {
        if registry.writers.contains(key) {
            return Err(WalError::State(String::from("库正在被写入")));
        }
        *registry.readers.entry(key.to_path_buf()).or_insert(0) += 1;
        return Ok(());
    }
    if registry.writers.contains(key) || registry.readers.contains_key(key) {
        return Err(WalError::State(String::from("库已被其他写者占用")));
    }
    registry.writers.insert(key.to_path_buf());
    Ok(())
}

fn drop_registry(key: &Path, shared: bool) {
    let mut registry = registry();
    if !shared {
        registry.writers.remove(key);
        return;
    }
    if let Some(count) = registry.readers.get_mut(key) {
        *count -= 1;
        if *count == 0 {
            registry.readers.remove(key);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::io;
    use std::io::Write;

    fn workspace(name: &str) -> PathBuf {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .expect("仓库根")
            .join("temp")
            .join("wal")
            .join(name);
        let _ = fs::remove_dir_all(&root);
        fs::create_dir_all(&root).expect("建目录");
        root
    }

    #[test]
    fn exclusive_blocks_second_writer_and_reader() {
        let root = workspace("rust-file-lock");
        let path = root.join("store.lock");
        {
            let mut writer = acquire(&path, false, true).expect("排它锁");
            assert!(writer.is_open());
            assert!(matches!(
                acquire(&path, false, false),
                Err(WalError::State(_))
            ));
            assert!(matches!(
                acquire(&path, true, false),
                Err(WalError::State(_))
            ));
            writer.release();
            assert!(!writer.is_open());
            writer.release();
        }
        let reopened = acquire(&path, false, false).expect("释放后重取");
        drop(reopened);
    }

    #[test]
    fn shared_readers_coexist_and_block_writer() {
        let root = workspace("rust-file-lock-shared");
        let path = root.join("store.lock");
        let mut first = acquire(&path, true, true).expect("首个读者");
        let second = acquire(&path, true, false).expect("第二个读者");
        assert!(second.is_open());
        assert!(matches!(
            acquire(&path, false, false),
            Err(WalError::State(_))
        ));
        drop(second);
        first.release();
        let writer = acquire(&path, false, false).expect("读者退出后写者");
        drop(writer);
    }

    #[test]
    fn open_errors_leave_registry_clean() {
        let root = workspace("rust-file-lock-error");
        let missing = root.join("missing").join("store.lock");
        assert!(matches!(
            acquire(&missing, false, false),
            Err(WalError::Io(_))
        ));
        fs::create_dir_all(root.join("missing")).expect("建子目录");
        let lock = acquire(&missing, false, false).expect("失败未占登记");
        drop(lock);

        assert!(matches!(acquire(&root, false, false), Err(WalError::Io(_))));
        let file = root.join("store.lock");
        let mut handle = File::create(&file).expect("建文件");
        handle.write_all(b"x").expect("写文件");
        drop(handle);
        let lock = acquire(&file, false, false).expect("目录失败未占登记");
        drop(lock);
    }

    #[test]
    fn registry_tolerates_missing_entries() {
        let key = std::path::absolute("wal-lock-missing").expect("绝对路径");
        drop_registry(&key, true);
        drop_registry(&key, false);
    }

    #[test]
    fn blocked_errors_map_to_state_or_io() {
        assert!(matches!(
            blocked_writer(TryLockError::WouldBlock),
            WalError::State(message) if message == "库已被其他写者占用"
        ));
        assert!(matches!(
            blocked_reader(TryLockError::WouldBlock),
            WalError::State(message) if message == "库正在被写入"
        ));
        assert!(matches!(
            blocked_writer(TryLockError::Error(io::Error::from_raw_os_error(5))),
            WalError::Io(_)
        ));
        assert!(matches!(
            blocked_reader(TryLockError::Error(io::Error::from_raw_os_error(5))),
            WalError::Io(_)
        ));
    }
}
