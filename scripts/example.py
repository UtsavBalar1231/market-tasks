"""Preview the invented example in an empty directory without using personal settings."""
import os
from pathlib import Path
import tempfile


def main():
    if any(Path.cwd().iterdir()):
        raise SystemExit("Use an empty directory for the offline example.")
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home, USERPROFILE=home, CHARTMUNSHI_CONFIG="", MPLCONFIGDIR=home)
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import mail

        for name, title, bars in (
            ("trend", "Midcaps and moving average", [112, 110, 108, 105, 101, 99]),
            ("stock_EXAMPLECO", "EXAMPLECO", [480, 486, 489, 495, 499, 500]),
        ):
            fig, ax = plt.subplots(figsize=(7, 3), layout="constrained")
            ax.plot(bars, marker="o", label="Close")
            ax.axhline(100 if name == "trend" else 475, ls="--", c="gray", label="Average")
            ax.set_title(f"Illustration only · {title}")
            ax.legend()
            fig.savefig(name + ".png")
            plt.close(fig)
        Path("history.json").write_text("{}", encoding="utf-8")
        mail.build(Path(__file__).resolve().parents[1] / "guides/examples/B.json")


if __name__ == "__main__":
    main()
