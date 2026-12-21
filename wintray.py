"""Native Windows notification-area icon, without an extra runtime dependency."""
import os


class Tray:
    def __init__(self, root, show):
        if os.name != 'nt':
            raise OSError('Windows notification area unavailable')
        import ctypes as c
        from ctypes import wintypes as w
        user32, shell32, kernel32 = c.windll.user32, c.windll.shell32, c.windll.kernel32
        LRESULT = c.c_ssize_t
        WNDPROC = c.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

        class WNDCLASS(c.Structure):
            _fields_ = [('style',w.UINT),('lpfnWndProc',WNDPROC),('cbClsExtra',c.c_int),
                        ('cbWndExtra',c.c_int),('hInstance',w.HINSTANCE),('hIcon',w.HICON),
                        ('hCursor',w.HANDLE),('hbrBackground',w.HBRUSH),('lpszMenuName',w.LPCWSTR),
                        ('lpszClassName',w.LPCWSTR)]

        class ICONDATA(c.Structure):
            # Full modern NOTIFYICONDATAW layout, including GUID and balloon icon.
            _fields_ = [('cbSize',w.DWORD),('hWnd',w.HWND),('uID',w.UINT),
                        ('uFlags',w.UINT),('uCallbackMessage',w.UINT),('hIcon',w.HICON),
                        ('szTip',w.WCHAR*128),('dwState',w.DWORD),('dwStateMask',w.DWORD),
                        ('szInfo',w.WCHAR*256),('uVersion',w.UINT),('szInfoTitle',w.WCHAR*64),
                        ('dwInfoFlags',w.DWORD),('guidItem',c.c_byte*16),('hBalloonIcon',w.HICON)]

        def fn(lib, name, args, result):
            f = getattr(lib,name)
            f.argtypes, f.restype = args, result
            return f

        get_module = fn(kernel32,'GetModuleHandleW',[w.LPCWSTR],w.HMODULE)
        register = fn(user32,'RegisterClassW',[c.POINTER(WNDCLASS)],w.ATOM)
        unregister = fn(user32,'UnregisterClassW',[w.LPCWSTR,w.HINSTANCE],w.BOOL)
        create = fn(user32,'CreateWindowExW',[w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,
                    c.c_int,c.c_int,c.c_int,c.c_int,w.HWND,w.HMENU,w.HINSTANCE,w.LPVOID],w.HWND)
        default = fn(user32,'DefWindowProcW',[w.HWND,w.UINT,w.WPARAM,w.LPARAM],LRESULT)
        destroy = fn(user32,'DestroyWindow',[w.HWND],w.BOOL)
        load_icon = fn(user32,'LoadIconW',[w.HINSTANCE,c.c_void_p],w.HICON)
        register_message = fn(user32,'RegisterWindowMessageW',[w.LPCWSTR],w.UINT)
        notify = fn(shell32,'Shell_NotifyIconW',[w.DWORD,c.POINTER(ICONDATA)],w.BOOL)
        taskbar_created = register_message('TaskbarCreated')
        message = 0x8001
        self.hwnd = None
        self.data = None
        self.active = False
        self.klass = f'HandoffSealTray{os.getpid()}'
        self.instance = get_module(None)
        self._unregister, self._destroy, self._notify = unregister,destroy,notify

        @WNDPROC
        def procedure(hwnd, msg, wp, lp):
            if msg == message and lp in (0x0202,0x0203,0x0205):
                root.after_idle(show)
                return 0
            if msg == taskbar_created and self.data is not None:
                self.active = bool(notify(0,c.byref(self.data)))
                if not self.active:
                    root.after_idle(show)
                return 0
            return default(hwnd,msg,wp,lp)

        self._procedure = procedure
        cls = WNDCLASS()
        cls.lpfnWndProc, cls.hInstance, cls.lpszClassName = procedure,self.instance,self.klass
        if not register(c.byref(cls)):
            raise OSError('Notification area registration failed')
        try:
            self.hwnd = create(0,self.klass,'HandoffSealTray',0,0,0,0,0,None,None,self.instance,None)
            if not self.hwnd:
                raise OSError('Notification area window unavailable')
            data = self.data = ICONDATA()
            data.cbSize, data.hWnd, data.uID = c.sizeof(data),self.hwnd,1
            data.uFlags, data.uCallbackMessage = 7,message
            data.hIcon, data.szTip = load_icon(None,32512),'HandoffSeal — click to reopen'
            self.active = bool(notify(0,c.byref(data)))
            if not self.active:
                raise OSError('Notification area unavailable')
        except BaseException:
            self.close()
            raise

    def close(self):
        import ctypes as c
        if self.hwnd:
            if self.data is not None:
                self._notify(2,c.byref(self.data))
            self._destroy(self.hwnd)
            self.hwnd = None
        self.active = False
        self._unregister(self.klass,self.instance)
