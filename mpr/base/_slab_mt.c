/*
 * Copyright (C) 2026 Quant1X <wangfengxy@sina.cn>
 * SPDX-License-Identifier: MIT
 *
 * `slab_mt` 的 CPython 扩展绑定。
 *
 * 引擎仍是 `slab_mt.zig` 编出的动态库: 扩展在 `configure()` 时按路径加载它并缓存函数指针,
 * 之后每次调用都是直接 C 调用, 不再经 ctypes 的参数编组。每个线程的堆用 `Py_tss_t` 保存,
 * 免掉 Python 侧 `threading.local()` 的每次属性查找。语义、错误码与 ctypes 绑定一致。
 */

#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#endif

#include "slab_mt.h"

/// 动态库导出的函数, `configure()` 时解析一次
typedef struct {
    slab_mt_pool *(*create)(uint64_t capacity, uint64_t page_size, uint32_t min_shift, uint32_t max_heaps,
                            int *out_code);
    void (*destroy)(slab_mt_pool *pool);
    slab_mt_heap *(*heap_new)(slab_mt_pool *pool, int *out_code);
    int (*heap_alloc)(slab_mt_heap *heap, uint64_t size, uint64_t *out_offset);
    int (*heap_alloc_zeroed)(slab_mt_heap *heap, uint64_t size, uint64_t *out_offset);
    int (*heap_free)(slab_mt_heap *heap, uint64_t offset);
    int (*reset)(slab_mt_pool *pool);
    int (*write)(slab_mt_pool *pool, uint64_t offset, const void *src, uint64_t len);
    int (*read)(slab_mt_pool *pool, uint64_t offset, void *dst, uint64_t len);
    int (*stats)(slab_mt_pool *pool, slab_mt_stats_t *out);
} slab_api;

static slab_api api;
static int api_ready = 0;
#ifdef _WIN32
static HMODULE lib_handle = NULL;
#else
static void *lib_handle = NULL;
#endif

/// 池对象: 持有引擎句柄与当前线程的堆
typedef struct {
    PyObject_HEAD
    slab_mt_pool *pool;
    Py_tss_t heap_key;
    int key_ready;
    unsigned long long capacity;
    unsigned long long page_size;
    unsigned int min_shift;
    unsigned int max_heaps;
} PoolObject;

static PyTypeObject PoolType;

/// 错误码到 Python 异常的映射, 与 `mpr/base/slab_mt.py` 的 `_raise` 一致
static void raise_code(int code) {
    switch (code) {
        case 1:
            PyErr_SetString(PyExc_ValueError, "slab_mt: 参数非法");
            break;
        case 2:
            PyErr_SetString(PyExc_ValueError, "slab_mt: 偏移非法");
            break;
        case 3:
            PyErr_SetString(PyExc_ValueError, "slab_mt: 该块所在页已回收");
            break;
        case 4:
            PyErr_SetString(PyExc_MemoryError, "slab_mt: 内存池已耗尽");
            break;
        case 5:
            PyErr_SetString(PyExc_RuntimeError, "slab_mt: 句柄或指针为空");
            break;
        case 6:
            PyErr_SetString(PyExc_RuntimeError, "slab_mt: 线程堆已用完, 调大 max_heaps");
            break;
        default: {
            char message[64];
            snprintf(message, sizeof(message), "slab_mt: 未知错误码 %d", code);
            PyErr_SetString(PyExc_RuntimeError, message);
            break;
        }
    }
}

static slab_mt_pool *require_pool(PoolObject *self) {
    if (self->pool == NULL) {
        PyErr_SetString(PyExc_RuntimeError, "SharedSlabPool 已关闭");
        return NULL;
    }
    return self->pool;
}

/// 取当前线程的堆, 首次使用时领一个
static slab_mt_heap *require_heap(PoolObject *self) {
    slab_mt_pool *pool = require_pool(self);
    if (pool == NULL) {
        return NULL;
    }
    slab_mt_heap *heap = (slab_mt_heap *)PyThread_tss_get(&self->heap_key);
    if (heap != NULL) {
        return heap;
    }
    int code = 0;
    heap = api.heap_new(pool, &code);
    if (heap == NULL) {
        raise_code(code);
        return NULL;
    }
    if (PyThread_tss_set(&self->heap_key, heap) != 0) {
        PyErr_SetString(PyExc_RuntimeError, "slab_mt: 无法保存线程堆");
        return NULL;
    }
    return heap;
}

static PyObject *pool_new(PyTypeObject *type, PyObject *args, PyObject *kwargs) {
    (void)args;
    (void)kwargs;
    PoolObject *self = (PoolObject *)type->tp_alloc(type, 0);
    if (self == NULL) {
        return NULL;
    }
    self->pool = NULL;
    self->key_ready = 0;
    return (PyObject *)self;
}

static int pool_init(PoolObject *self, PyObject *args, PyObject *kwargs) {
    static char *keys[] = {"capacity", "page_size", "min_shift", "max_heaps", NULL};
    unsigned long long capacity = 0;
    unsigned long long page_size = 65536;
    unsigned int min_shift = 3;
    unsigned int max_heaps = 64;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "K|KII", keys, &capacity, &page_size, &min_shift,
                                     &max_heaps)) {
        return -1;
    }
    if (!api_ready) {
        PyErr_SetString(PyExc_RuntimeError, "slab_mt: 动态库未配置, 先调用 _slab_mt.configure");
        return -1;
    }
    if (self->pool != NULL) {
        PyErr_SetString(PyExc_RuntimeError, "SharedSlabPool 已初始化");
        return -1;
    }
    if (!self->key_ready) {
        if (PyThread_tss_create(&self->heap_key) != 0) {
            PyErr_SetString(PyExc_RuntimeError, "slab_mt: 无法创建线程局部存储");
            return -1;
        }
        self->key_ready = 1;
    }
    int code = 0;
    slab_mt_pool *pool = api.create(capacity, page_size, min_shift, max_heaps, &code);
    if (pool == NULL) {
        raise_code(code);
        return -1;
    }
    self->pool = pool;
    self->capacity = capacity;
    self->page_size = page_size;
    self->min_shift = min_shift;
    self->max_heaps = max_heaps;
    return 0;
}

static void pool_dealloc(PoolObject *self) {
    if (self->pool != NULL) {
        api.destroy(self->pool);
        self->pool = NULL;
    }
    if (self->key_ready) {
        PyThread_tss_delete(&self->heap_key);
        self->key_ready = 0;
    }
    Py_TYPE(self)->tp_free((PyObject *)self);
}

static PyObject *pool_alloc(PoolObject *self, PyObject *arg) {
    long long size = PyLong_AsLongLong(arg);
    if (size == -1 && PyErr_Occurred()) {
        return NULL;
    }
    slab_mt_heap *heap = require_heap(self);
    if (heap == NULL) {
        return NULL;
    }
    if (size < 0) {
        raise_code(1);
        return NULL;
    }
    uint64_t offset = 0;
    int code = api.heap_alloc(heap, (uint64_t)size, &offset);
    if (code != 0) {
        raise_code(code);
        return NULL;
    }
    return PyLong_FromUnsignedLongLong(offset);
}

static PyObject *pool_alloc_zeroed(PoolObject *self, PyObject *arg) {
    long long size = PyLong_AsLongLong(arg);
    if (size == -1 && PyErr_Occurred()) {
        return NULL;
    }
    slab_mt_heap *heap = require_heap(self);
    if (heap == NULL) {
        return NULL;
    }
    if (size < 0) {
        raise_code(1);
        return NULL;
    }
    uint64_t offset = 0;
    int code = api.heap_alloc_zeroed(heap, (uint64_t)size, &offset);
    if (code != 0) {
        raise_code(code);
        return NULL;
    }
    return PyLong_FromUnsignedLongLong(offset);
}

static PyObject *pool_free(PoolObject *self, PyObject *arg) {
    unsigned long long offset = PyLong_AsUnsignedLongLong(arg);
    if (offset == (unsigned long long)-1 && PyErr_Occurred()) {
        return NULL;
    }
    slab_mt_heap *heap = require_heap(self);
    if (heap == NULL) {
        return NULL;
    }
    int code = api.heap_free(heap, offset);
    if (code != 0) {
        raise_code(code);
        return NULL;
    }
    Py_RETURN_NONE;
}

static PyObject *pool_reset(PoolObject *self, PyObject *ignored) {
    (void)ignored;
    slab_mt_pool *pool = require_pool(self);
    if (pool == NULL) {
        return NULL;
    }
    int code = api.reset(pool);
    if (code != 0) {
        raise_code(code);
        return NULL;
    }
    Py_RETURN_NONE;
}

static PyObject *pool_write(PoolObject *self, PyObject *args) {
    unsigned long long offset = 0;
    Py_buffer view;
    if (!PyArg_ParseTuple(args, "Ky*", &offset, &view)) {
        return NULL;
    }
    slab_mt_pool *pool = require_pool(self);
    if (pool == NULL) {
        PyBuffer_Release(&view);
        return NULL;
    }
    int code = api.write(pool, offset, view.buf, (uint64_t)view.len);
    PyBuffer_Release(&view);
    if (code != 0) {
        raise_code(code);
        return NULL;
    }
    Py_RETURN_NONE;
}

static PyObject *pool_read(PoolObject *self, PyObject *args) {
    unsigned long long offset = 0;
    Py_ssize_t size = 0;
    if (!PyArg_ParseTuple(args, "Kn", &offset, &size)) {
        return NULL;
    }
    slab_mt_pool *pool = require_pool(self);
    if (pool == NULL) {
        return NULL;
    }
    if (size < 0) {
        PyErr_Format(PyExc_ValueError, "读取长度必须非负: %zd", size);
        return NULL;
    }
    PyObject *buffer = PyBytes_FromStringAndSize(NULL, size);
    if (buffer == NULL) {
        return NULL;
    }
    if (size != 0) {
        int code = api.read(pool, offset, PyBytes_AS_STRING(buffer), (uint64_t)size);
        if (code != 0) {
            Py_DECREF(buffer);
            raise_code(code);
            return NULL;
        }
    }
    return buffer;
}

/// 用 `mpr.base.slab_mt` 里的 dataclass 组装统计快照
static PyObject *build_stats(slab_mt_stats_t *raw) {
    PyObject *module = PyImport_ImportModule("mpr.base.slab_mt");
    if (module == NULL) {
        return NULL;
    }
    PyObject *slot_class = PyObject_GetAttrString(module, "SlotStats");
    PyObject *pool_class = PyObject_GetAttrString(module, "PoolStats");
    if (slot_class == NULL || pool_class == NULL) {
        Py_XDECREF(slot_class);
        Py_XDECREF(pool_class);
        Py_DECREF(module);
        return NULL;
    }

    PyObject *slots = PyTuple_New((Py_ssize_t)raw->nclasses);
    if (slots == NULL) {
        goto fail;
    }
    for (uint32_t index = 0; index < raw->nclasses; index += 1) {
        PyObject *item = PyObject_CallFunction(
            slot_class, "KKK", (unsigned long long)raw->class_size[index],
            (unsigned long long)raw->class_total[index], (unsigned long long)raw->class_used[index]);
        if (item == NULL) {
            Py_DECREF(slots);
            goto fail;
        }
        PyTuple_SET_ITEM(slots, (Py_ssize_t)index, item);
    }

    PyObject *result = PyObject_CallFunction(
        pool_class, "KKIIKKKKO", (unsigned long long)raw->capacity, (unsigned long long)raw->page_size,
        raw->pages_total, raw->pages_free, (unsigned long long)raw->bytes_used,
        (unsigned long long)raw->bytes_free, raw->heaps_used, raw->heaps_total, slots);
    Py_DECREF(slots);
    Py_DECREF(slot_class);
    Py_DECREF(pool_class);
    Py_DECREF(module);
    return result;

fail:
    Py_XDECREF(slot_class);
    Py_XDECREF(pool_class);
    Py_DECREF(module);
    return NULL;
}

static PyObject *pool_stats(PoolObject *self, PyObject *ignored) {
    (void)ignored;
    slab_mt_pool *pool = require_pool(self);
    if (pool == NULL) {
        return NULL;
    }
    slab_mt_stats_t raw;
    int code = api.stats(pool, &raw);
    if (code != 0) {
        raise_code(code);
        return NULL;
    }
    return build_stats(&raw);
}

static PyObject *pool_close(PoolObject *self, PyObject *ignored) {
    (void)ignored;
    if (self->pool != NULL) {
        api.destroy(self->pool);
        self->pool = NULL;
    }
    Py_RETURN_NONE;
}

static PyObject *pool_get_capacity(PoolObject *self, void *closure) {
    (void)closure;
    return PyLong_FromUnsignedLongLong(self->capacity);
}

static PyObject *pool_get_page_size(PoolObject *self, void *closure) {
    (void)closure;
    return PyLong_FromUnsignedLongLong(self->page_size);
}

static PyObject *pool_get_min_shift(PoolObject *self, void *closure) {
    (void)closure;
    return PyLong_FromUnsignedLong(self->min_shift);
}

static PyObject *pool_get_max_heaps(PoolObject *self, void *closure) {
    (void)closure;
    return PyLong_FromUnsignedLong(self->max_heaps);
}

static PyMethodDef pool_methods[] = {
    {"alloc", (PyCFunction)pool_alloc, METH_O, "从当前线程的堆分配, 返回池内字节偏移"},
    {"alloc_zeroed", (PyCFunction)pool_alloc_zeroed, METH_O, "分配并清零, 返回池内字节偏移"},
    {"free", (PyCFunction)pool_free, METH_O, "释放偏移; 可在任意线程调用"},
    {"reset", (PyCFunction)pool_reset, METH_NOARGS, "释放全池并重建页池"},
    {"write", (PyCFunction)pool_write, METH_VARARGS, "把 bytes 写到池内偏移处"},
    {"read", (PyCFunction)pool_read, METH_VARARGS, "从池内偏移处读 size 字节"},
    {"stats", (PyCFunction)pool_stats, METH_NOARGS, "取统计快照"},
    {"close", (PyCFunction)pool_close, METH_NOARGS, "释放池; 幂等"},
    {NULL, NULL, 0, NULL},
};

static PyGetSetDef pool_getset[] = {
    {"capacity", (getter)pool_get_capacity, NULL, "池容量 (字节)", NULL},
    {"page_size", (getter)pool_get_page_size, NULL, "页大小 (字节)", NULL},
    {"min_shift", (getter)pool_get_min_shift, NULL, "最小槽的位移", NULL},
    {"max_heaps", (getter)pool_get_max_heaps, NULL, "线程堆上限", NULL},
    {NULL, NULL, NULL, NULL, NULL},
};

static PyTypeObject PoolType = {
    PyVarObject_HEAD_INIT(NULL, 0)
    .tp_name = "mpr.base._slab_mt.SharedSlabPool",
    .tp_basicsize = sizeof(PoolObject),
    .tp_dealloc = (destructor)pool_dealloc,
    .tp_flags = Py_TPFLAGS_DEFAULT,
    .tp_doc = "每线程堆的 slab 内存池 (C 扩展绑定)",
    .tp_methods = pool_methods,
    .tp_getset = pool_getset,
    .tp_init = (initproc)pool_init,
    .tp_new = pool_new,
};

/// 解析动态库里的函数; 缺哪个就报哪个
static int resolve_symbols(void) {
    struct {
        const char *name;
        void **slot;
    } table[] = {
        {"slab_mt_new", (void **)&api.create},
        {"slab_mt_destroy", (void **)&api.destroy},
        {"slab_mt_heap_new", (void **)&api.heap_new},
        {"slab_mt_heap_alloc", (void **)&api.heap_alloc},
        {"slab_mt_heap_alloc_zeroed", (void **)&api.heap_alloc_zeroed},
        {"slab_mt_heap_free", (void **)&api.heap_free},
        {"slab_mt_reset", (void **)&api.reset},
        {"slab_mt_write", (void **)&api.write},
        {"slab_mt_read", (void **)&api.read},
        {"slab_mt_stats", (void **)&api.stats},
    };
    for (size_t index = 0; index < sizeof(table) / sizeof(table[0]); index += 1) {
#ifdef _WIN32
        void *symbol = (void *)GetProcAddress(lib_handle, table[index].name);
#else
        void *symbol = dlsym(lib_handle, table[index].name);
#endif
        if (symbol == NULL) {
            PyErr_Format(PyExc_RuntimeError, "slab_mt: 动态库缺少符号 %s", table[index].name);
            return -1;
        }
        *table[index].slot = symbol;
    }
    return 0;
}

static PyObject *module_configure(PyObject *module, PyObject *arg) {
    (void)module;
    if (api_ready) {
        Py_RETURN_NONE;
    }
    const char *path = PyUnicode_AsUTF8(arg);
    if (path == NULL) {
        return NULL;
    }
#ifdef _WIN32
    lib_handle = LoadLibraryA(path);
#else
    lib_handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
#endif
    if (lib_handle == NULL) {
        PyErr_Format(PyExc_RuntimeError, "slab_mt: 无法加载动态库 %s", path);
        return NULL;
    }
    if (resolve_symbols() != 0) {
        return NULL;
    }
    api_ready = 1;
    Py_RETURN_NONE;
}

static PyMethodDef module_methods[] = {
    {"configure", (PyCFunction)module_configure, METH_O, "加载并绑定 slab_mt 动态库, 只生效一次"},
    {NULL, NULL, 0, NULL},
};

static struct PyModuleDef module_def = {
    PyModuleDef_HEAD_INIT,
    .m_name = "mpr.base._slab_mt",
    .m_doc = "slab_mt 的 CPython 扩展绑定: 直接调用动态库, 不经 ctypes 编组",
    .m_size = -1,
    .m_methods = module_methods,
};

PyMODINIT_FUNC PyInit__slab_mt(void) {
    if (PyType_Ready(&PoolType) < 0) {
        return NULL;
    }
    PyObject *module = PyModule_Create(&module_def);
    if (module == NULL) {
        return NULL;
    }
    Py_INCREF(&PoolType);
    if (PyModule_AddObject(module, "SharedSlabPool", (PyObject *)&PoolType) < 0) {
        Py_DECREF(&PoolType);
        Py_DECREF(module);
        return NULL;
    }
    return module;
}
