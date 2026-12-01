#define COBJMACROS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <ocidl.h>
#include <oleauto.h>
#include <stdio.h>
#include <wchar.h>

#define PATH_CAP 32768
#define OPEN_COMMAND 1
#define LIBRARY_RESOURCE 100
#define EVENT_CREATE 1
#define EVENT_BEGIN_OPEN 2
#define EVENT_OPEN 3
#define EVENT_DESTROY 5

static HMODULE module;
static IConnectionPoint *connection;
static DWORD cookie;
static IID event_iid;
static HANDLE panel_process;
static wchar_t request_path[PATH_CAP];
static wchar_t panel_script[PATH_CAP];
static wchar_t pending[PATH_CAP];
static wchar_t last_open[PATH_CAP];
static DWORD sequence;

static void trace(const char *event, HRESULT status) {
    wchar_t file[MAX_PATH];
    DWORD length = GetTempPathW(MAX_PATH, file);
    if (!length || length >= MAX_PATH ||
        swprintf(file + length, MAX_PATH - length, L"vgc-rtw-%lu.log", GetCurrentProcessId()) <= 0) return;
    HANDLE log = CreateFileW(file, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                             NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_TEMPORARY, NULL);
    if (log == INVALID_HANDLE_VALUE) return;
    char line[160];
    int chars = snprintf(line, sizeof(line), "%s 0x%08lX\r\n", event, (unsigned long)status);
    if (chars > 0 && (size_t)chars < sizeof(line)) {
        DWORD written;
        WriteFile(log, line, (DWORD)chars, &written, NULL);
    }
    CloseHandle(log);
}

static BOOL path_has_suffix(const wchar_t *path, const wchar_t *suffix) {
    size_t length = wcslen(path), tail = wcslen(suffix);
    return length >= tail && _wcsicmp(path + length - tail, suffix) == 0;
}

static BOOL paths_ready(void) {
    if (request_path[0]) return TRUE;
    DWORD length = GetModuleFileNameW(module, panel_script, PATH_CAP);
    if (!length || length == PATH_CAP) return FALSE;
    wchar_t *separator = wcsrchr(panel_script, L'\\');
    if (!separator) return FALSE;
    *separator = L'\0';
    separator = wcsrchr(panel_script, L'\\');
    if (!separator) return FALSE;
    if (wcscpy_s(separator + 1, PATH_CAP - (separator + 1 - panel_script),
                 L"show_in_kompas.py") != 0) return FALSE;

    wchar_t temp[PATH_CAP];
    length = GetTempPathW(PATH_CAP, temp);
    if (!length || length >= PATH_CAP) return FALSE;
    return swprintf(request_path, PATH_CAP, L"%lsvgc-kompas-%lu-%llu.txt",
                    temp, GetCurrentProcessId(), (unsigned long long)GetTickCount64()) > 0;
}

static BOOL write_request(const wchar_t *source) {
    wchar_t temp[PATH_CAP];
    if (swprintf(temp, PATH_CAP, L"%ls.tmp", request_path) < 0) return FALSE;
    HANDLE file = CreateFileW(temp, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS,
                              FILE_ATTRIBUTE_TEMPORARY, NULL);
    if (file == INVALID_HANDLE_VALUE) return FALSE;
    wchar_t header[24];
    int chars = swprintf(header, 24, L"\xfeff%lu\n", ++sequence);
    DWORD written, size = (DWORD)(wcslen(source) * sizeof(wchar_t));
    BOOL ok = chars > 0 && WriteFile(file, header, (DWORD)(chars * sizeof(wchar_t)), &written, NULL)
              && WriteFile(file, source, size, &written, NULL) && written == size;
    CloseHandle(file);
    if (ok) ok = MoveFileExW(temp, request_path, MOVEFILE_REPLACE_EXISTING);
    if (!ok) DeleteFileW(temp);
    return ok;
}

static BOOL open_panel(const wchar_t *source) {
    if (!paths_ready()) return FALSE;
    if (panel_process) {
        if (WaitForSingleObject(panel_process, 0) == WAIT_TIMEOUT) return write_request(source);
        CloseHandle(panel_process);
        panel_process = NULL;
    }
    if (!write_request(source[0] ? source : last_open)) return FALSE;
    wchar_t launcher[PATH_CAP];
    DWORD bytes = sizeof(launcher);
    BOOL configured = RegGetValueW(HKEY_CURRENT_USER, L"Software\\VgcAssemblyCheck", L"Python",
                                  RRF_RT_REG_SZ, NULL, launcher, &bytes) == ERROR_SUCCESS;
    if (!configured) {
        UINT length = GetWindowsDirectoryW(launcher, PATH_CAP);
        if (!length || length >= PATH_CAP ||
            wcscat_s(launcher, PATH_CAP, L"\\py.exe") != 0) return FALSE;
    }
    wchar_t command[PATH_CAP];
    if (swprintf(command, PATH_CAP, L"\"%ls\" %ls\"%ls\" --native-request \"%ls\"",
                 launcher, configured ? L"" : L"-3.14 ", panel_script, request_path) < 0) return FALSE;
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    startup.cb = sizeof(startup);
    if (!CreateProcessW(launcher, command, NULL, NULL, FALSE, CREATE_NO_WINDOW,
                        NULL, NULL, &startup, &process)) return FALSE;
    CloseHandle(process.hThread);
    panel_process = process.hProcess;
    return TRUE;
}

static HRESULT STDMETHODCALLTYPE sink_query(IDispatch *self, REFIID iid, void **out) {
    if (!out) return E_POINTER;
    *out = NULL;
    if (!IsEqualIID(iid, &IID_IUnknown) && !IsEqualIID(iid, &IID_IDispatch)
        && !IsEqualIID(iid, &event_iid)) return E_NOINTERFACE;
    *out = self;
    return S_OK;
}

/* Static sink owned by the loaded application module. */
static ULONG STDMETHODCALLTYPE sink_addref(IDispatch *self) { (void)self; return 2; }
static ULONG STDMETHODCALLTYPE sink_release(IDispatch *self) { (void)self; return 1; }
static HRESULT STDMETHODCALLTYPE sink_count(IDispatch *self, UINT *count) {
    (void)self;
    if (!count) return E_POINTER;
    *count = 0;
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE sink_type(IDispatch *self, UINT index, LCID locale, ITypeInfo **info) {
    (void)self; (void)index; (void)locale; (void)info;
    return E_NOTIMPL;
}
static HRESULT STDMETHODCALLTYPE sink_names(IDispatch *self, REFIID iid, LPOLESTR *names,
                                           UINT count, LCID locale, DISPID *ids) {
    (void)self; (void)iid; (void)names; (void)count; (void)locale; (void)ids;
    return E_NOTIMPL;
}

static HRESULT STDMETHODCALLTYPE sink_invoke(IDispatch *self, DISPID id, REFIID iid, LCID locale,
                                            WORD flags, DISPPARAMS *args, VARIANT *result,
                                            EXCEPINFO *exception, UINT *error_arg) {
    (void)self; (void)iid; (void)locale; (void)flags; (void)exception; (void)error_arg;
    if (result) {
        VariantInit(result);
        V_VT(result) = VT_BOOL;
        V_BOOL(result) = VARIANT_TRUE;
    }
    if (id == EVENT_BEGIN_OPEN) {
        pending[0] = L'\0';
        for (UINT i = 0; args && i < args->cArgs; ++i) {
            if (V_VT(&args->rgvarg[i]) == VT_BSTR && V_BSTR(&args->rgvarg[i])) {
                wcsncpy_s(pending, PATH_CAP, V_BSTR(&args->rgvarg[i]), _TRUNCATE);
                break;
            }
        }
    } else if (id == EVENT_OPEN || id == EVENT_CREATE) {
        LONG type = args && args->cArgs >= 2 && V_VT(&args->rgvarg[0]) == VT_I4
                    ? V_I4(&args->rgvarg[0]) : 0;
        BOOL step_import = path_has_suffix(pending, L".step") || path_has_suffix(pending, L".stp");
        /* API5 reports type 5 for a part and 6 for an assembly. STEP can import as a part. */
        if ((id == EVENT_OPEN && (type == 6 || path_has_suffix(pending, L".a3d"))) ||
            (step_import && (id == EVENT_OPEN || type == 5 || type == 6))) {
            wcscpy_s(last_open, PATH_CAP, pending);
            open_panel(pending);
        }
        pending[0] = L'\0';
    } else if (id == EVENT_DESTROY) {
        if (request_path[0]) DeleteFileW(request_path);
    }
    return S_OK;
}

static IDispatchVtbl sink_vtable = {
    sink_query, sink_addref, sink_release, sink_count, sink_type, sink_names, sink_invoke
};
static IDispatch sink = { &sink_vtable };

static BOOL event_iid_from_library(ITypeLib *library) {
    ITypeInfo *type = NULL;
    BOOL found = FALSE;
    for (UINT i = 0; i < ITypeLib_GetTypeInfoCount(library) && !found; ++i) {
        BSTR name = NULL;
        if (SUCCEEDED(ITypeLib_GetDocumentation(library, i, &name, NULL, NULL, NULL))) {
            if (name && _wcsicmp(name, L"ksKompasObjectNotify") == 0 &&
                SUCCEEDED(ITypeLib_GetTypeInfo(library, i, &type))) {
                TYPEATTR *attributes = NULL;
                if (SUCCEEDED(ITypeInfo_GetTypeAttr(type, &attributes))) {
                    event_iid = attributes->guid;
                    found = TRUE;
                    ITypeInfo_ReleaseTypeAttr(type, attributes);
                }
                ITypeInfo_Release(type);
            }
            SysFreeString(name);
        }
    }
    return found;
}

static BOOL lookup_event_iid(IDispatch *application) {
    static const GUID api5 = {0x0422828c, 0xf174, 0x495e, {0xac, 0x5d, 0xd3, 0x10, 0x14, 0xdb, 0xbe, 0x87}};
    static const GUID api7 = {0x69ac2981, 0x37c0, 0x4379, {0x84, 0xfd, 0x5d, 0xd2, 0xf3, 0xc0, 0xa5, 0x20}};
    ITypeInfo *type = NULL;
    ITypeLib *library = NULL;
    UINT index;
    if (SUCCEEDED(IDispatch_GetTypeInfo(application, 0, 0, &type))) {
        HRESULT status = ITypeInfo_GetContainingTypeLib(type, &library, &index);
        ITypeInfo_Release(type);
        if (SUCCEEDED(status)) {
            BOOL found = event_iid_from_library(library);
            ITypeLib_Release(library);
            if (found) return TRUE;
        }
    }
    const GUID *libraries[] = {&api5, &api7};
    for (UINT i = 0; i < ARRAYSIZE(libraries); ++i) {
        if (SUCCEEDED(LoadRegTypeLib(libraries[i], 1, 0, 0, &library))) {
            BOOL found = event_iid_from_library(library);
            ITypeLib_Release(library);
            if (found) return TRUE;
        }
    }
    return FALSE;
}

unsigned int WINAPI LIBRARYID(void) {
    trace("LIBRARYID", S_OK);
    return LIBRARY_RESOURCE;
}

char *WINAPI LIBRARYNAME(void) {
    static char name[] = "VGC";
    trace("LIBRARYNAME", S_OK);
    return name;
}

void WINAPI LIBRARYENTRY(unsigned int command) {
    trace("LIBRARYENTRY", (HRESULT)command);
    if (command == OPEN_COMMAND && !open_panel(L"")) {
        MessageBoxW(NULL, L"Не удалось запустить ВГЦ. Проверьте Python 3.14 x64 и расположение библиотеки.",
                    L"Проверка собираемости (ВГЦ)", MB_OK | MB_ICONERROR);
    }
}

BOOL WINAPI LibInterfaceNotifyEntry(IDispatch *application) {
    trace("LibInterfaceNotifyEntry", application ? S_OK : E_POINTER);
    if (connection || !application) return FALSE;
    if (!lookup_event_iid(application)) {
        trace("event IID lookup", TYPE_E_ELEMENTNOTFOUND);
        return FALSE;
    }
    IConnectionPointContainer *container = NULL;
    HRESULT status = IDispatch_QueryInterface(application, &IID_IConnectionPointContainer,
                                               (void **)&container);
    trace("IConnectionPointContainer", status);
    if (FAILED(status)) return FALSE;
    status = IConnectionPointContainer_FindConnectionPoint(container, &event_iid, &connection);
    trace("FindConnectionPoint", status);
    IConnectionPointContainer_Release(container);
    if (SUCCEEDED(status)) {
        status = IConnectionPoint_Advise(connection, (IUnknown *)&sink, &cookie);
        trace("Advise", status);
        if (FAILED(status)) {
            IConnectionPoint_Release(connection);
            connection = NULL;
        } else {
            // The connection point can retain this static sink until KOMPAS exits.
            HMODULE pinned;
            GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN,
                               (LPCWSTR)&sink, &pinned);
        }
    }
    return FALSE;
}

BOOL WINAPI DllMain(HINSTANCE dll, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        module = dll;
        DisableThreadLibraryCalls(dll);
    } else if (reason == DLL_PROCESS_DETACH && panel_process) {
        CloseHandle(panel_process);
    }
    return TRUE;
}
