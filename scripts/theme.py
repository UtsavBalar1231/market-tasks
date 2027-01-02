"""Colours for the emails, the charts and the PDF. Pick one with "theme" in the settings.

  python3 theme.py      list the themes

Palettes named after editor themes follow those projects' published colours. To add one, copy a line: ten colours, then whether it is dark.
"""
import config

#            page      card      raised    line      text      softer    muted     good      bad       caution   info      dark
THEMES = {
    "catppuccin": ("#11111B", "#1E1E2E", "#292A3C", "#3B3D52", "#E2E8FB", "#CDD6F4", "#A6ADC8", "#A6E3A1", "#F38BA8", "#F9E2AF", "#89B4FA", True),
    "evergreen": ("#000000", "#0A130E", "#13211A", "#23382C", "#EAF2E6", "#CBD8C6", "#93A893", "#A7C080", "#E67E80", "#DBBC7F", "#7FBBB3", True),  # true black, for AMOLED screens
    "rose-pine": ("#13111C", "#1F1D2E", "#26233A", "#403D52", "#F0EEFC", "#D9D6EE", "#A5A1BF", "#9CCFD8", "#EB6F92", "#F6C177", "#C4A7E7", True),
    "nord": ("#242933", "#2E3440", "#3B4252", "#4C566A", "#ECEFF4", "#D8DEE9", "#ABB5C6", "#A3BE8C", "#D98087", "#EBCB8B", "#88C0D0", True),
    "tokyo-night": ("#13141C", "#1A1B26", "#24283B", "#3B4261", "#DDE3FF", "#C0CAF5", "#949DC4", "#9ECE6A", "#F7768E", "#E0AF68", "#7AA2F7", True),
    "gruvbox": ("#1D2021", "#282828", "#3C3836", "#504945", "#FBF1C7", "#EBDBB2", "#B3A594", "#B8BB26", "#FB6A58", "#FABD2F", "#83A598", True),
    "midnight": ("#0A0F1E", "#121A2E", "#1B2540", "#26314D", "#EEF2FA", "#C9D2E5", "#9AA7C0", "#00B894", "#EB6263", "#D99A1C", "#4C9BF0", True),
    "latte": ("#E6E9EF", "#FFFFFF", "#F2F4F8", "#D5D9E3", "#3A3D54", "#4C4F69", "#5F627A", "#2F7D32", "#C2304F", "#8F5B00", "#2A62D0", False),
}


def mix(a, b, t):
    """Colour a with t of b mixed in."""
    p = [int(x[i:i + 2], 16) for x in (a, b) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(p[i] * (1 - t) + p[i + 3] * t):02X}" for i in range(3))


NAME = config.get("theme")
PAGE, CARD, LIFT, LINE, INK, SOFT, MUTED, GOOD, BAD, WARN, INFO, DARK = THEMES[NAME]
TONE = {k: (mix(CARD, c, .2 if DARK else .13), mix(c, INK, .35 if DARK else .2)) for k, c in (("good", GOOD), ("bad", BAD), ("warn", WARN), ("info", INFO))}
TONE["flat"] = (LIFT, SOFT)
LINK = mix(INFO, INK, .25)


def contrast(a, b):
    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]; v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


if __name__ == "__main__":
    for n, t in THEMES.items():
        print(f"{n}{' (in use)' if n == NAME else ''}: {'dark' if t[-1] else 'light; Gmail recolours it if your phone is in dark mode'}")
