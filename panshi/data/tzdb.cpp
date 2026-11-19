// Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
// SPDX-License-Identifier: MIT

// rapidjson 里用了 std::numeric_limits<T>::max; Windows 的 max 宏会把它顶掉。
#ifdef _WIN32
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#define _CRT_SECURE_NO_WARNINGS
#endif

#include <curl/curl.h>
#include <minizip/unzip.h>
#include <openssl/evp.h>
#include <rapidjson/document.h>

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <mutex>
#include <optional>
#include <string>
#include <system_error>
#include <thread>
#include <vector>

#include "tzdb.hpp"

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#include <sys/stat.h>
#else
#include <fcntl.h>
#include <unistd.h>
#endif

namespace panshi::data::detail {
    using namespace std::chrono_literals;

    namespace fs = std::filesystem;

    namespace {
        constexpr const char *kIndexUrl       = "https://pypi.org/pypi/tzdata/json";
        constexpr const char *kUserAgent      = "panshi (+https://codeberg.org/quant1x/foundations)";
        constexpr const char *kZoneinfoPrefix = "tzdata/zoneinfo/";
        constexpr const char *kZonesFile      = "tzdata/zones";
        constexpr const char *kZonesList      = "zones";
        constexpr const char *kCurrentFile    = "current";
        constexpr const char *kVersionFile    = "version";
        constexpr const char *kCheckedFile    = "checked";
        constexpr const char *kIanaFile       = "iana";
        constexpr auto        kRequestTimeout = std::chrono::seconds(20);
        constexpr auto        kLockTimeout    = std::chrono::seconds(30);
        constexpr auto        kLockStale      = std::chrono::minutes(10);

        std::string trim(std::string text) {
            const auto not_space = [](unsigned char ch) { return std::isspace(ch) == 0; };
            text.erase(text.begin(), std::find_if(text.begin(), text.end(), not_space));
            text.erase(std::find_if(text.rbegin(), text.rend(), not_space).base(), text.end());
            return text;
        }

        std::string env_value(const char *key) {
            const char *raw = std::getenv(key);
            return raw == nullptr ? std::string{} : trim(raw);
        }

        fs::path home_dir() {
            for (const char *key : {"PANSHI_HOME", "HOME", "USERPROFILE"}) {
                if (auto value = env_value(key); !value.empty()) {
                    return fs::path(value);
                }
            }
            return fs::temp_directory_path();
        }

        std::optional<std::string> read_text(const fs::path &path) {
            std::ifstream stream(path, std::ios::binary);
            if (!stream) {
                return std::nullopt;
            }
            std::string text((std::istreambuf_iterator<char>(stream)), std::istreambuf_iterator<char>());
            return text;
        }

        void write_atomic(const fs::path &path, const std::string &text) {
            std::error_code error;
            if (!path.parent_path().empty()) {
                fs::create_directories(path.parent_path(), error);
            }
            fs::path temporary = path;
            temporary += ".tmp";
            {
                std::ofstream stream(temporary, std::ios::binary | std::ios::trunc);
                if (!stream) {
                    throw TzdbError("写入 " + temporary.string() + " 失败");
                }
                stream << text;
            }
            error.clear();
            fs::rename(temporary, path, error);
            if (error) {
                // Windows 不允许 rename 覆盖已存在的文件: 先删再改名
                fs::remove(path, error);
                error.clear();
                fs::rename(temporary, path, error);
                if (error) {
                    throw TzdbError("改名 " + path.string() + " 失败");
                }
            }
        }

        std::string today() {
            std::time_t now = std::time(nullptr);
            std::tm     parts{};
#ifdef _WIN32
            gmtime_s(&parts, &now);
#else
            gmtime_r(&now, &parts);
#endif
            char buffer[16];
            std::snprintf(
                buffer, sizeof(buffer), "%04d-%02d-%02d", parts.tm_year + 1900, parts.tm_mon + 1, parts.tm_mday);
            return buffer;
        }

        std::optional<std::string> current(const fs::path &base) {
            for (int attempt = 0; attempt < 3; ++attempt) {
                auto text = read_text(base / kCurrentFile);
                if (!text) {
                    std::this_thread::sleep_for(20ms);
                    continue;
                }
                auto version = trim(text->substr(0, text->find('\n')));
                if (version.empty() || version.find('/') != std::string::npos ||
                    version.find('\\') != std::string::npos || version == "." || version == "..") {
                    return std::nullopt;
                }
                auto sentinel = read_text(base / version / kVersionFile);
                if (!sentinel || trim(*sentinel) != version) {
                    return std::nullopt;
                }
                return version;
            }
            return std::nullopt;
        }

        bool checked_today(const fs::path &base) {
            auto text = read_text(base / kCheckedFile);
            return text && trim(*text) == today();
        }

        void mark_checked(const fs::path &base) {
            try {
                write_atomic(base / kCheckedFile, today() + "\n");
            } catch (const TzdbError &) {
                // 标记失败不影响数据可用性
            }
        }

        int open_exclusive(const fs::path &path) {
#ifdef _WIN32
            return _wopen(path.c_str(), _O_CREAT | _O_EXCL | _O_WRONLY | _O_BINARY, _S_IREAD | _S_IWRITE);
#else
            return ::open(path.c_str(), O_CREAT | O_EXCL | O_WRONLY, 0644);
#endif
        }

        bool lock_stale(const fs::path &path) {
            std::error_code error;
            auto            stamp = fs::last_write_time(path, error);
            if (error) {
                return false;
            }
            return fs::file_time_type::clock::now() - stamp > kLockStale;
        }

        class Lock {
        public:
            explicit Lock(fs::path path) : path_(std::move(path)) {}

            ~Lock() {
                std::error_code error;
                fs::remove(path_, error);
            }

            Lock(const Lock &)            = delete;
            Lock &operator=(const Lock &) = delete;

        private:
            fs::path path_;
        };

        Lock acquire_lock(const fs::path &base) {
            const fs::path path     = base / ".lock";
            const auto     deadline = std::chrono::steady_clock::now() + kLockTimeout;
            while (true) {
                const int handle = open_exclusive(path);
                if (handle >= 0) {
#ifdef _WIN32
                    _close(handle);
#else
                    ::close(handle);
#endif
                    return Lock(path);
                }
                std::error_code error;
                if (!fs::exists(path, error)) {
                    throw TzdbError("创建锁 " + path.string() + " 失败");
                }
                if (lock_stale(path)) {
                    fs::remove(path, error);
                    continue;
                }
                if (std::chrono::steady_clock::now() >= deadline) {
                    throw TzdbError("等待 tzdb 锁超时: " + path.string());
                }
                std::this_thread::sleep_for(100ms);
            }
        }

        void ensure_curl() {
            static std::once_flag flag;
            std::call_once(flag, [] { curl_global_init(CURL_GLOBAL_DEFAULT); });
        }

        std::size_t write_body(char *data, std::size_t size, std::size_t count, void *user) {
            auto *out = static_cast<std::string *>(user);
            out->append(data, size * count);
            return size * count;
        }

        std::string http_get(const std::string &url) {
            ensure_curl();
            CURL *curl = curl_easy_init();
            if (curl == nullptr) {
                throw TzdbError("curl 初始化失败");
            }
            std::string body;
            curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
            curl_easy_setopt(curl, CURLOPT_FOLLOWLOCATION, 1L);
            curl_easy_setopt(curl, CURLOPT_USERAGENT, kUserAgent);
            curl_easy_setopt(curl, CURLOPT_TIMEOUT, static_cast<long>(kRequestTimeout.count()));
            curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, write_body);
            curl_easy_setopt(curl, CURLOPT_WRITEDATA, &body);
            const CURLcode code   = curl_easy_perform(curl);
            long           status = 0;
            curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &status);
            curl_easy_cleanup(curl);
            if (code != CURLE_OK) {
                throw TzdbError("下载失败 " + url + ": " + curl_easy_strerror(code));
            }
            if (status != 200) {
                throw TzdbError("下载失败 " + url + ": HTTP " + std::to_string(status));
            }
            return body;
        }

        std::string sha256_hex(const std::string &data) {
            unsigned char digest[EVP_MAX_MD_SIZE];
            unsigned int  length  = 0;
            EVP_MD_CTX   *context = EVP_MD_CTX_new();
            EVP_DigestInit_ex(context, EVP_sha256(), nullptr);
            EVP_DigestUpdate(context, data.data(), data.size());
            EVP_DigestFinal_ex(context, digest, &length);
            EVP_MD_CTX_free(context);
            static const char *hex = "0123456789abcdef";
            std::string        text;
            text.reserve(length * 2);
            for (unsigned int index = 0; index < length; ++index) {
                text.push_back(hex[digest[index] >> 4]);
                text.push_back(hex[digest[index] & 0x0F]);
            }
            return text;
        }

        struct MemStream {
            const std::string *data;
            ZPOS64_T           position;
        };

        voidpf ZCALLBACK mem_open(voidpf opaque, const void *, int) {
            return new MemStream{static_cast<const std::string *>(opaque), 0};
        }

        uLong ZCALLBACK mem_read(voidpf, voidpf stream, void *buffer, uLong size) {
            auto      *state     = static_cast<MemStream *>(stream);
            const auto remaining = state->data->size() - static_cast<std::size_t>(state->position);
            const auto count     = std::min<std::size_t>(size, remaining);
            if (count > 0) {
                std::memcpy(buffer, state->data->data() + state->position, count);
                state->position += count;
            }
            return static_cast<uLong>(count);
        }

        uLong ZCALLBACK mem_write(voidpf, voidpf, const void *, uLong) {
            return 0;
        }

        ZPOS64_T ZCALLBACK mem_tell(voidpf, voidpf stream) {
            return static_cast<MemStream *>(stream)->position;
        }

        long ZCALLBACK mem_seek(voidpf, voidpf stream, ZPOS64_T offset, int origin) {
            auto    *state = static_cast<MemStream *>(stream);
            ZPOS64_T base  = 0;
            switch (origin) {
                case SEEK_SET:
                    base = 0;
                    break;
                case SEEK_CUR:
                    base = state->position;
                    break;
                case SEEK_END:
                    base = state->data->size();
                    break;
                default:
                    return -1;
            }
            const ZPOS64_T target = base + offset;
            if (target > state->data->size()) {
                return -1;
            }
            state->position = target;
            return 0;
        }

        int ZCALLBACK mem_close(voidpf, voidpf stream) {
            delete static_cast<MemStream *>(stream);
            return 0;
        }

        int ZCALLBACK mem_error(voidpf, voidpf) {
            return 0;
        }

        zlib_filefunc64_def memory_file_funcs(const std::string &blob) {
            zlib_filefunc64_def funcs{};
            funcs.zopen64_file = mem_open;
            funcs.zread_file   = mem_read;
            funcs.zwrite_file  = mem_write;
            funcs.ztell64_file = mem_tell;
            funcs.zseek64_file = mem_seek;
            funcs.zclose_file  = mem_close;
            funcs.zerror_file  = mem_error;
            funcs.opaque       = const_cast<std::string *>(&blob);
            return funcs;
        }

        void guard(const std::string &relative) {
            if (relative.empty() || relative.front() == '/' || relative.find('\\') != std::string::npos ||
                relative.find(':') != std::string::npos) {
                throw TzdbError("wheel 条目越界: " + relative);
            }
            std::size_t start = 0;
            while (start <= relative.size()) {
                const auto end  = relative.find('/', start);
                const auto part = relative.substr(start, end == std::string::npos ? std::string::npos : end - start);
                if (part.empty() || part == "." || part == "..") {
                    throw TzdbError("wheel 条目越界: " + relative);
                }
                if (end == std::string::npos) {
                    break;
                }
                start = end + 1;
            }
        }

        std::string iana_of(const std::string &source) {
            std::size_t start = 0;
            while (start < source.size()) {
                const auto end  = source.find('\n', start);
                const auto line = source.substr(start, end == std::string::npos ? std::string::npos : end - start);
                const std::string prefix = "# version ";
                if (line.rfind(prefix, 0) == 0) {
                    return trim(line.substr(prefix.size()));
                }
                if (end == std::string::npos) {
                    break;
                }
                start = end + 1;
            }
            return {};
        }

        std::vector<std::string> zones_of(const std::string &source) {
            std::vector<std::string> names;
            std::size_t              start = 0;
            while (start <= source.size()) {
                const auto end = source.find('\n', start);
                auto line      = trim(source.substr(start, end == std::string::npos ? std::string::npos : end - start));
                if (!line.empty() && line.front() != '#') {
                    names.push_back(line);
                }
                if (end == std::string::npos) {
                    break;
                }
                start = end + 1;
            }
            std::sort(names.begin(), names.end());
            names.erase(std::unique(names.begin(), names.end()), names.end());
            return names;
        }

        std::string read_entry(unzFile archive) {
            std::string     payload;
            std::size_t     total = 0;
            unz_file_info64 info{};
            if (unzGetCurrentFileInfo64(archive, &info, nullptr, 0, nullptr, 0, nullptr, 0) != UNZ_OK) {
                throw TzdbError("读取 zip 条目信息失败");
            }
            payload.resize(static_cast<std::size_t>(info.uncompressed_size));
            if (unzOpenCurrentFile(archive) != UNZ_OK) {
                throw TzdbError("打开 zip 条目失败");
            }
            while (total < payload.size()) {
                const auto want = static_cast<unsigned int>(std::min<std::size_t>(payload.size() - total, 1u << 20));
                const int  got  = unzReadCurrentFile(archive, payload.data() + total, want);
                if (got < 0) {
                    unzCloseCurrentFile(archive);
                    throw TzdbError("解压 zip 条目失败");
                }
                total += static_cast<std::size_t>(got);
            }
            unzCloseCurrentFile(archive);
            return payload;
        }

        void
        extract(const std::string &blob, const fs::path &part, std::string &iana, std::vector<std::string> &listed) {
            zlib_filefunc64_def funcs   = memory_file_funcs(blob);
            unzFile             archive = unzOpen2_64(nullptr, &funcs);
            if (archive == nullptr) {
                throw TzdbError("wheel 不是合法 zip");
            }
            unz_global_info64 global{};
            if (unzGetGlobalInfo64(archive, &global) != UNZ_OK) {
                unzClose(archive);
                throw TzdbError("读取 zip 目录失败");
            }
            for (ZPOS64_T index = 0; index < global.number_entry; ++index) {
                char            name[2048] = {};
                unz_file_info64 info{};
                if (unzGetCurrentFileInfo64(archive, &info, name, sizeof(name), nullptr, 0, nullptr, 0) != UNZ_OK) {
                    unzClose(archive);
                    throw TzdbError("读取 zip 条目名失败");
                }
                std::string entry_name(name);
                if (entry_name == kZonesFile) {
                    listed = zones_of(read_entry(archive));
                } else if (entry_name.rfind(kZoneinfoPrefix, 0) == 0) {
                    const auto relative = entry_name.substr(std::strlen(kZoneinfoPrefix));
                    guard(relative);
                    auto payload = read_entry(archive);
                    if (relative == "tzdata.zi") {
                        iana = iana_of(payload);
                    } else if (payload.rfind("TZif", 0) == 0) {
                        const fs::path  target = part / "tzdata" / "zoneinfo" / fs::path(relative);
                        std::error_code error;
                        fs::create_directories(target.parent_path(), error);
                        std::ofstream stream(target, std::ios::binary | std::ios::trunc);
                        stream.write(payload.data(), static_cast<std::streamsize>(payload.size()));
                        if (!stream) {
                            unzClose(archive);
                            throw TzdbError("写入 " + target.string() + " 失败");
                        }
                    }
                }
                if (index + 1 < global.number_entry && unzGoToNextFile(archive) != UNZ_OK) {
                    unzClose(archive);
                    throw TzdbError("遍历 zip 条目失败");
                }
            }
            unzClose(archive);
        }

        std::pair<std::string, std::string> pick_wheel(const rapidjson::Document &index) {
            for (const auto &item : index["urls"].GetArray()) {
                if (!item.HasMember("filename") || !item["filename"].IsString()) {
                    continue;
                }
                const std::string filename = item["filename"].GetString();
                const bool yanked = item.HasMember("yanked") && item["yanked"].IsBool() && item["yanked"].GetBool();
                if (yanked || filename.size() < 14 ||
                    filename.compare(filename.size() - 14, 14, "-none-any.whl") != 0) {
                    continue;
                }
                if (!item.HasMember("url") || !item["url"].IsString() || !item.HasMember("digests")) {
                    continue;
                }
                const std::string url     = item["url"].GetString();
                const auto       &digests = item["digests"];
                if (!digests.IsObject() || !digests.HasMember("sha256") || !digests["sha256"].IsString()) {
                    continue;
                }
                std::string digest = digests["sha256"].GetString();
                std::transform(digest.begin(), digest.end(), digest.begin(), [](unsigned char ch) {
                    return static_cast<char>(std::tolower(ch));
                });
                if (!url.empty() && !digest.empty()) {
                    return {url, digest};
                }
            }
            throw TzdbError("索引里没有可用的 tzdata wheel");
        }

        void install(const fs::path &base, const std::string &version, const std::string &blob) {
            const fs::path  final_dir = base / version;
            std::error_code error;
            if (fs::exists(final_dir / kVersionFile, error)) {
                write_atomic(base / kCurrentFile, version + "\n");
                return;
            }
            const fs::path part = base / (version + ".part");
            fs::remove_all(part, error);
            try {
                std::string              iana;
                std::vector<std::string> listed;
                std::error_code          create_error;
                fs::create_directories(part / "tzdata" / "zoneinfo", create_error);
                extract(blob, part, iana, listed);
                if (!iana.empty()) {
                    write_atomic(part / kIanaFile, iana + "\n");
                }
                if (!listed.empty()) {
                    std::string text;
                    for (const auto &name : listed) {
                        text += name;
                        text += '\n';
                    }
                    write_atomic(part / kZonesList, text);
                }
                write_atomic(part / kVersionFile, version + "\n");
                fs::rename(part, final_dir, error);
                if (error) {
                    fs::remove_all(part, error);
                    throw TzdbError("改名 " + final_dir.string() + " 失败");
                }
            } catch (...) {
                fs::remove_all(part, error);
                throw;
            }
            write_atomic(base / kCurrentFile, version + "\n");
        }

        void refresh(const fs::path &base) {
            Lock       lock            = acquire_lock(base);
            const auto current_version = current(base);
            if (current_version && checked_today(base)) {
                return;
            }
            const std::string   raw = http_get(kIndexUrl);
            rapidjson::Document index;
            index.Parse(raw.c_str(), raw.size());
            if (index.HasParseError() || !index.IsObject() || !index.HasMember("info") || !index.HasMember("urls")) {
                throw TzdbError("索引缺少 info / urls 或不是合法 JSON");
            }
            const auto       &info    = index["info"];
            const std::string version = info.HasMember("version") && info["version"].IsString()
                                            ? trim(info["version"].GetString())
                                            : "";
            if (version.empty()) {
                throw TzdbError("索引里没有版本号");
            }
            if (current_version && *current_version == version) {
                mark_checked(base);
                return;
            }
            const auto [url, expected] = pick_wheel(index);
            const std::string blob     = http_get(url);
            const std::string actual   = sha256_hex(blob);
            if (actual != expected) {
                throw TzdbError("wheel 摘要不符: 期望 " + expected + ", 实际 " + actual);
            }
            install(base, version, blob);
            mark_checked(base);
        }

        std::filesystem::path version_dir(const fs::path &base) {
            const auto version = current(base);
            if (!version) {
                throw TzdbError("tzdb 尚未就绪: " + base.string());
            }
            return base / *version;
        }

        std::vector<std::string> scan_zoneinfo(const fs::path &root) {
            std::vector<std::string> names;
            std::error_code          error;
            for (const auto &entry : fs::recursive_directory_iterator(root, error)) {
                if (error || !entry.is_regular_file()) {
                    continue;
                }
                std::ifstream stream(entry.path(), std::ios::binary);
                char          magic[4] = {};
                stream.read(magic, sizeof(magic));
                if (stream.gcount() != 4 || std::strncmp(magic, "TZif", 4) != 0) {
                    continue;
                }
                names.push_back(fs::relative(entry.path(), root, error).generic_string());
            }
            std::sort(names.begin(), names.end());
            return names;
        }
    }  // namespace

    TzdbError::TzdbError(const std::string &message) : std::runtime_error(message) {
    }

    std::filesystem::path root() {
        if (auto value = env_value("PANSHI_TZDB_DIR"); !value.empty()) {
            return fs::path(value);
        }
        return home_dir() / ".quant1x" / "meta" / "tzdb";
    }

    bool managed() {
        return !env_value("PANSHI_TZDB_DIR").empty();
    }

    std::filesystem::path ensure() {
        const fs::path base = root();
        if (managed()) {
            const auto version = current(base);
            if (!version) {
                throw TzdbError(base.string() + " 是运维托管的目录, 但没有可用版本");
            }
            return base / *version;
        }
        std::error_code error;
        fs::create_directories(base, error);

        // 冷启动不看 checked: 本机没有数据时每次调用都尝试下载
        if (!current(base)) {
            try {
                refresh(base);
            } catch (const std::exception &) {
                if (const auto version = current(base)) {
                    return base / *version;
                }
                throw;
            }
            return version_dir(base);
        }
        if (!checked_today(base)) {
            try {
                refresh(base);
            } catch (const std::exception &) {
                // 已有数据: 刷新失败只沿用旧数据
            }
        }
        return version_dir(base);
    }

    std::filesystem::path zoneinfo_dir() {
        return ensure() / "tzdata" / "zoneinfo";
    }

    std::string iana_version() {
        const fs::path base    = root();
        const auto     version = current(base);
        if (!version) {
            return {};
        }
        auto text = read_text(base / *version / kIanaFile);
        return text ? trim(*text) : std::string{};
    }

    std::vector<std::string> listing(const std::filesystem::path &version_dir) {
        if (auto text = read_text(version_dir / kZonesList)) {
            auto names = zones_of(*text);
            if (!names.empty()) {
                return names;
            }
        }
        return scan_zoneinfo(version_dir / "tzdata" / "zoneinfo");
    }

}  // namespace panshi::data::detail
