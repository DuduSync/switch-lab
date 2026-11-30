// Minimal X11 probe for headless pipeline validation: key/click changes color.
// Build: clang xprobe.c -o xprobe -lX11
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <stdio.h>
#include <unistd.h>

int main(void) {
    Display *d = XOpenDisplay(NULL);
    if (!d) { fprintf(stderr, "XOpenDisplay failed\n"); return 1; }
    int s = DefaultScreen(d);
    Window w = XCreateSimpleWindow(d, RootWindow(d, s), 100, 100, 420, 260, 0,
                                   BlackPixel(d, s), WhitePixel(d, s));
    XStoreName(d, w, "switch-lab xprobe");
    XSelectInput(d, w, KeyPressMask | ButtonPressMask | ExposureMask);
    XMapWindow(d, w);
    XFlush(d);
    unsigned long colors[] = { WhitePixel(d, s), 0x0000ff00, 0x000000ff, 0x00ffff00 };
    int idx = 0;
    printf("READY\n"); fflush(stdout);
    for (;;) {
        XEvent e;
        XNextEvent(d, &e);
        if (e.type == KeyPress || e.type == ButtonPress) {
            char buf[32];
            if (e.type == KeyPress) {
                KeySym ks = XLookupKeysym(&e.xkey, 0);
                snprintf(buf, sizeof(buf), "%s", XKeysymToString(ks));
                if (ks == 'q' || ks == XK_Escape) break;
            } else snprintf(buf, sizeof(buf), "button%d", e.xbutton.button);
            idx = (idx + 1) % 4;
            XSetWindowBackground(d, w, colors[idx]);
            XClearWindow(d, w); XFlush(d);
            printf("EVENT %s color=%d\n", buf, idx); fflush(stdout);
        }
    }
    XCloseDisplay(d);
    return 0;
}
