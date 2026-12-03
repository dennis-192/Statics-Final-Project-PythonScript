#!/usr/bin/env python3
"""Prob. 5-42 crawler crane, smart solution: a moving counterweight (terminal).

The counterweight moves with the car weight. The hand-solution equations are
solved for how far behind A it must be (no rail limit) to make N_A = N_B.

Run on Windows (PowerShell):   py counterweight_terminal.py
Run on a Mac (Terminal):       python3 counterweight_terminal.py
Keep counterweight_balancer.py in the same folder: the math and crane body
constants come from it. Units: lb and ft.
"""
import ctypes
import os
import shutil
import sys
import time
from ctypes import wintypes

from counterweight_balancer import L, W_C, X_C, balance

WINDOWS = os.name == "nt"
if WINDOWS:
    import msvcrt                    # keyboard input on Windows
else:
    import select                    # keyboard input on Mac and Linux
    import termios
    import tty

# label, key, min, max, step, default, unit, decimals
SLIDERS = [
    ("Car weight", "W", 0, 20000, 100, 3500, "lb", 0),
    ("Car distance past B", "d", 0, 30, 0.5, 10, "ft", 1),
    ("Counterweight weight", "cw", 2000, 12000, 250, 5000, "lb", 0),
]

WIDTH = 78                   # drawing width, characters
X_MIN, X_MAX = -66.0, 56.0   # ft shown in the drawing
BAR = 24                     # slider bar width, characters
SCREEN_COLS, SCREEN_ROWS = 80, 32   # room the whole display needs
MATH_HIDDEN_ROWS = 17

GREEN, YELLOW, RED = "\033[92m", "\033[93m", "\033[91m"
MAGENTA, CYAN = "\033[95m", "\033[96m"
# Mac Terminal often has a white background, so use its normal text color there
WHITE = "\033[97m" if WINDOWS else "\033[39m"
BOLD, REVERSE, RESET = "\033[1m", "\033[7m", "\033[0m"

# one color per quantity, used in the sliders, drawing and math
CW_COLOR, CAR_COLOR, CRANE_COLOR, N_COLOR = MAGENTA, CYAN, YELLOW, GREEN
SLIDER_COLORS = {"W": CAR_COLOR, "d": CAR_COLOR, "cw": CW_COLOR}


def paint(color, text):
    return f"{color}{text}{RESET}"


def num(x):
    """1,234 for whole numbers, 1,234.50 otherwise."""
    x = round(x, 2) + 0.0                  # + 0.0 turns -0.0 into 0.0
    return f"{x:,.0f}" if x == int(x) else f"{x:,.2f}"


def col(x_ft):
    """Drawing column for a position in ft (x = 0 at A)."""
    c = round((x_ft - X_MIN) / (X_MAX - X_MIN) * (WIDTH - 1))
    return min(max(c, 0), WIDTH - 1)


def put(row, start, text):
    """Write text into a list of characters, clipped to the drawing."""
    for i, ch in enumerate(text):
        if 0 <= start + i < WIDTH:
            row[start + i] = ch


def draw(values, r):
    rows = [[" "] * WIDTH for _ in range(9)]
    a, b = col(0), col(L)
    car = col(L + values["d"])

    # boom and hanging car
    boom_start = col(13)
    put(rows[0], boom_start, "_" * (car - boom_start) + ".")
    put(rows[1], boom_start - 1, "/")
    put(rows[1], car, "|")
    put(rows[2], boom_start - 2, "/")
    put(rows[2], car - 2, "[car]")

    # crane body
    left, right = col(-1), col(16)
    put(rows[3], left, "+" + "-" * (right - left - 1) + "+")
    put(rows[4], left, "|" + "CRANE".center(right - left - 1) + "|")

    # counterweight, with the line drawn from it to A so it moves with it
    off_screen = r["s"] > 63.0         # too far back to draw to scale
    cw_col = col(-min(r["s"], 63.0))
    put(rows[5], cw_col, "-" * (a - cw_col))
    put(rows[4], cw_col - 2, "[CW]")
    s_text = f"s={r['s']:.1f} ft"
    if off_screen:
        s_text = "<< " + s_text
    # centered over the counterweight, but never on top of the crane body
    text_col = min(cw_col - len(s_text) // 2, left - len(s_text) - 1)
    put(rows[3], max(0, text_col), s_text)

    # tracks, ground and labels
    put(rows[5], a, "(" + "o" * (b - a - 1) + ")")
    put(rows[6], 0, "=" * WIDTH)
    put(rows[6], a, "A")
    put(rows[6], b, "B")
    put(rows[7], a, "^")
    put(rows[7], b, "^")
    n_a, n_b = f"N_A={r['N_A']:,.0f}", f"N_B={r['N_B']:,.0f}"
    put(rows[8], a - 4, n_a)
    put(rows[8], b - 3, n_b)

    # add colors after the layout so they don't shift any columns
    lines = ["".join(row).rstrip() for row in rows]
    for color, words in ((CAR_COLOR, ["[car]"]), (CRANE_COLOR, ["CRANE"]),
                         (CW_COLOR, ["[CW]", s_text]), (N_COLOR, [n_a, n_b, "^"])):
        for word in words:
            lines = [line.replace(word, paint(color, word)) for line in lines]
    return lines


def math_lines(values, r):
    """The hand solution's equations, with the distance s as the unknown."""
    W, d, W_cw = values["W"], values["d"], values["cw"]
    s = r["s_ideal"]        # what the equations give, even if it's ahead of A
    half = (W_cw + W_C + W) / 2

    cw = paint(CW_COLOR, num(W_cw))
    crane = paint(CRANE_COLOR, num(W_C))
    car = paint(CAR_COLOR, num(W))
    n = paint(N_COLOR, num(half))
    s_name = paint(CW_COLOR, "s")

    def title(text):
        return paint(BOLD + REVERSE + WHITE, f" {text} ")

    def answer(color, text):
        return paint(BOLD + color, f">>  {text}")

    # moments about A: W_cw*s + known = 0
    m_crane, m_car, m_n = W_C * X_C, W * (L + d), half * L
    known = m_n - m_crane - m_car
    sign = "-" if known < 0 else "+"
    check = W_cw * (L + s) + W_C * (L - X_C) - half * L - W * d
    where = "behind A" if s >= 0 else "(negative = ahead of A)"

    # s as a straight line in car weight: s = start + rate * W
    start = (W_C * X_C - L * (W_cw + W_C) / 2) / W_cw
    rate = (d + L / 2) / W_cw

    return [
        title("STEP 1:  Sum Fy = 0, with N_A = N_B = N"),
        f"    N + N - {cw} - {crane} - {car} = 0",
        "    " + answer(N_COLOR, f"N = {num(half)} lb"),
        "",
        title("STEP 2:  Sum M_A = 0, solve for the distance s"),
        f"    {cw}({s_name}) - {crane}({X_C:g}) - {car}({L + d:g})"
        f" + {n}({L:g}) = 0",
        f"    {num(W_cw)} s - {num(m_crane)} - {num(m_car)} + {num(m_n)} = 0",
        f"    {num(W_cw)} s {sign} {num(abs(known))} = 0",
        "    " + answer(CW_COLOR, f"s = {num(s)} ft {where}"),
        "",
        title("STEP 3:  Check with Sum M_B = 0"),
        f"    {cw}({num(L + s)}) + {crane}({L - X_C:g}) - {n}({L:g})"
        f" - {car}({d:g}) = " + paint(BOLD + N_COLOR, num(check)),
        "",
        f"Moves {paint(BOLD, num(rate * 1000))} ft back per 1,000 lb of car"
        f"   (s = {start:.2f} + {rate:.5f}W)",
    ]


def render(values, selected, show_math=True):
    r = balance(values["W"], values["d"], W_cw=values["cw"])   # no rail limit

    lines = [paint(BOLD + WHITE, "Prob. 5-42 SMART SOLUTION: moving counterweight")]
    for i, (label, key, lo, hi, _, _, unit, dec) in enumerate(SLIDERS):
        filled = round((values[key] - lo) / (hi - lo) * BAR)
        bar = "#" * filled + "-" * (BAR - filled)
        text = f"{label:<22}[{bar}] {values[key]:>8,.{dec}f} {unit}"
        if i == selected:
            lines.append(f"> {REVERSE}{BOLD}{SLIDER_COLORS[key]}{text}{RESET}")
        else:
            lines.append(f"  {paint(BOLD + SLIDER_COLORS[key], text)}")

    lines.extend(draw(values, r))
    if r["s_ideal"] < 0:
        lines.append(paint(BOLD + RED, "NOT BALANCED: weight would need to go ahead "
                                       "of A. Shown stopped at A."))
    else:
        lines.append(paint(BOLD + REVERSE + CW_COLOR,
                           f"  COUNTERWEIGHT GOES {num(r['s'])} ft BEHIND A  "))

    if show_math:
        lines.append("")
        lines.extend(math_lines(values, r))

    lines.append("Up/Down: select  Left/Right: adjust  M: math  R: reset  Q: quit")

    # move to top left, redraw each line and clear leftovers
    print("\033[H" + "\n".join(line + "\033[K" for line in lines) + "\033[J",
          end="", flush=True)


class ConsoleWindow:
    """Fits the font to the window so the text grows and shrinks with it.

    Font control only works in the classic Windows console window (conhost).
    Elsewhere the display redraws on resize, and you zoom yourself:
    Ctrl and + or - in Windows Terminal, Command and + or - on a Mac.
    """
    FONT_MIN, FONT_MAX = 12, 72                     # font heights tried

    class FontInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.ULONG), ("nFont", wintypes.DWORD),
                    ("dwFontSize", wintypes._COORD),
                    ("FontFamily", wintypes.UINT), ("FontWeight", wintypes.UINT),
                    ("FaceName", wintypes.WCHAR * 32)]

    def __init__(self):
        self.can_fit = False
        if not WINDOWS:
            return
        self.k = ctypes.WinDLL("kernel32")
        self.u = ctypes.WinDLL("user32")
        k, u, font_p = self.k, self.u, ctypes.POINTER(self.FontInfo)
        k.GetConsoleWindow.restype = wintypes.HWND
        k.CreateFileW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.SetCurrentConsoleFontEx.argtypes = [wintypes.HANDLE, wintypes.BOOL, font_p]
        k.GetCurrentConsoleFontEx.argtypes = [wintypes.HANDLE, wintypes.BOOL, font_p]
        for check in (u.IsWindowVisible, u.IsIconic, u.IsZoomed):
            check.argtypes = [wintypes.HWND]
        u.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [
            wintypes.UINT]
        u.SetProcessDPIAware()                      # measure in real pixels
        self.hwnd = k.GetConsoleWindow()
        self.can_fit = bool(not os.environ.get("WT_SESSION") and self.hwnd
                            and u.IsWindowVisible(self.hwnd))

    def maximize(self):
        if self.can_fit:
            self.u.ShowWindow(self.hwnd, 3)
            time.sleep(0.3)

    def size(self):
        """Something that changes whenever the window is resized."""
        if not self.can_fit:
            return tuple(shutil.get_terminal_size())
        if self.u.IsIconic(self.hwnd):              # minimized
            return None
        rect = wintypes.RECT()
        self.u.GetClientRect(self.hwnd, ctypes.byref(rect))
        return (rect.right, rect.bottom)

    def fit(self, cols, rows):
        """Pick the largest font showing cols x rows without resizing the window."""
        size = self.size()
        if not self.can_fit or size is None:
            return
        width, height = size
        zoomed = self.u.IsZoomed(self.hwnd)
        outer = wintypes.RECT()
        self.u.GetWindowRect(self.hwnd, ctypes.byref(outer))

        # handle to whichever screen buffer is showing right now
        out = self.k.CreateFileW("CONOUT$", 0xC0000000, 3, None, 3, 0, None)

        def use(font_height):
            """Set the font and return the character cell size it produced."""
            font = self.FontInfo(ctypes.sizeof(self.FontInfo), 0,
                                 wintypes._COORD(0, font_height),
                                 54, 700, "Consolas")      # 700 = bold
            self.k.SetCurrentConsoleFontEx(out, False, ctypes.byref(font))
            self.k.GetCurrentConsoleFontEx(out, False, ctypes.byref(font))
            return font.dwFontSize.X, font.dwFontSize.Y

        low, high, best = self.FONT_MIN, self.FONT_MAX, self.FONT_MIN
        while low <= high:                          # binary search
            middle = (low + high) // 2
            cell_w, cell_h = use(middle)
            if cell_w * cols <= width and cell_h * rows <= height:
                best, low = middle, middle + 1
            else:
                high = middle - 1
        use(best)
        self.k.CloseHandle(out)

        # changing the font resizes the window, so put it back how the user had it
        if zoomed:
            self.u.ShowWindow(self.hwnd, 9)         # restore, then maximize again
            self.u.ShowWindow(self.hwnd, 3)
        else:                                       # keep position and layer
            self.u.SetWindowPos(self.hwnd, None, 0, 0, outer.right - outer.left,
                                outer.bottom - outer.top, 0x0002 | 0x0004)


def too_small(needed_rows):
    """Shows a note instead of a wrapped or cut-off display."""
    cols, rows = shutil.get_terminal_size()
    if cols >= WIDTH and rows >= needed_rows:
        return False
    print("\033[H\033[2JMake the window bigger\r\n(or zoom out).", end="", flush=True)
    return True


class Keyboard:
    """Reads single key presses on Windows, Mac and Linux.

    Use it in a "with" block so a Mac or Linux terminal is put back to normal.
    """
    WINDOWS_ARROWS = {"H": "up", "P": "down", "K": "left", "M": "right"}
    UNIX_ARROWS = {"A": "up", "B": "down", "D": "left", "C": "right"}

    def __enter__(self):
        if not WINDOWS:
            self.fd = sys.stdin.fileno()
            self.saved = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)        # keys arrive at once and aren't shown
        return self

    def __exit__(self, *error):
        if not WINDOWS:
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)

    def waiting(self, seconds):
        """True if a key is ready, waiting up to this long for one."""
        if not WINDOWS:
            return bool(select.select([self.fd], [], [], seconds)[0])
        if msvcrt.kbhit():
            return True
        time.sleep(seconds)
        return msvcrt.kbhit()

    def _byte(self):
        return os.read(self.fd, 1).decode("latin-1")

    def read(self):
        """Returns "up", "down", "left", "right" or the character typed."""
        if WINDOWS:
            key = msvcrt.getwch()
            if key in ("\x00", "\xe0"):          # arrow keys send two codes
                return self.WINDOWS_ARROWS.get(msvcrt.getwch(), "")
            return key
        key = self._byte()
        if key != "\x1b" or not self.waiting(0.05):
            return key                           # normal key, or Esc by itself
        if self._byte() not in ("[", "O"):
            return ""
        while self.waiting(0.05):                # arrows are Esc [ A to Esc [ D
            code = self._byte()
            if "@" <= code <= "~":               # last character of the code
                return self.UNIX_ARROWS.get(code, "")
        return ""


def wait_for_key(keyboard, window, redraw):
    """Waits for a key press, refitting and redrawing if the window is resized."""
    shown = previous = window.size()
    while not keyboard.waiting(0.15):
        now = window.size()
        # act once the size has stopped changing (the user finished dragging)
        if now is not None and now == previous and now != shown:
            redraw(resized=True)
            shown = now = window.size()
        previous = now
    return keyboard.read()

def defaults():
    return {s[1]: s[5] for s in SLIDERS}


def main():
    if not sys.stdin.isatty():
        sys.exit("Run this program in a terminal window.")
    if WINDOWS:
        os.system("")   # turns on ANSI colors and cursor codes in Windows consoles
    window = ConsoleWindow()
    values, selected, show_math = defaults(), 0, True

    def redraw(resized=False):
        # with the math hidden there are fewer rows, so the text can be bigger
        rows = SCREEN_ROWS if show_math else MATH_HIDDEN_ROWS
        if resized:
            window.fit(SCREEN_COLS, rows)
            time.sleep(0.1)
            print("\033[?25l\033[2J", end="")
        if not too_small(rows - 2):
            render(values, selected, show_math)

    # separate screen with the cursor hidden; restored on exit
    print("\033[?1049h\033[?25l\033[2J", end="", flush=True)
    window.maximize()
    refit = True
    try:
        with Keyboard() as keyboard:
            while True:
                redraw(resized=refit)
                refit = False
                key = wait_for_key(keyboard, window, redraw)
                if key == "up":
                    selected = (selected - 1) % len(SLIDERS)
                elif key == "down":
                    selected = (selected + 1) % len(SLIDERS)
                elif key in ("left", "right"):
                    _, name, lo, hi, step = SLIDERS[selected][:5]
                    change = step if key == "right" else -step
                    values[name] = min(max(values[name] + change, lo), hi)
                elif key.lower() == "m":
                    show_math = not show_math
                    refit = True
                elif key.lower() == "r":
                    values = defaults()
                elif key.lower() == "q" or key in ("\x1b", "\x03"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        print(RESET + "\033[?25h\033[?1049l", end="", flush=True)

if __name__ == "__main__":
    main()
