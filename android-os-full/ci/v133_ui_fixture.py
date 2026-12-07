import re
import shutil
import sys
from pathlib import Path

# Extract exactly the UI heredocs used by the pinned Observatory bootstrap.
# This is an authenticated frontend fixture, not a generated Android APK.
base = Path(sys.argv[1]).read_text()
dest = Path(sys.argv[2])
dest.mkdir(parents=True, exist_ok=True)


def heredoc(name):
    match = re.search(
        r"^cat > " + re.escape(name) + r" <<'EOF'\n(.*?)^EOF$",
        base,
        re.MULTILINE | re.DOTALL,
    )
    assert match, name
    return match.group(1)


shell = heredoc("ui.jsx")
profile = Path("android-os-profiles/profile-ui.jsx").read_text()
start = shell.index("function App(){")
end = shell.index("createRoot(document.getElementById('root'))", start)
(dest / "ui.jsx").write_text(shell[:start] + profile + "\n" + shell[end:])
(dest / "index.html").write_text(heredoc("app/src/main/assets/index.html"))
p = Path("android-os-profiles/bootstrap.sh").read_text()
css = re.search(
    r'with Path\("app/src/main/assets/style.css"\).open\("a"\) as f:\n    f.write\("""(.*?)"""\)',
    p,
    re.DOTALL,
)
assert css
(dest / "style.css").write_text(heredoc("app/src/main/assets/style.css") + css.group(1))
shutil.copyfile("android-os-profiles/health-policy.mjs", dest / "health-policy.mjs")
