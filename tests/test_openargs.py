"""起動引数（パス・--line・--find）の読み取り。"""
import shellreg


def test_パスだけ():
    assert shellreg.parse_open_args(["a.md"]) == {"path": "a.md", "line": None, "find": None}
    assert shellreg.parse_open_args([]) == {"path": None, "line": None, "find": None}


def test_行と語を指定できる_順序は問わない():
    r = shellreg.parse_open_args(["a.md", "--line", "12", "--find", "修繕 積立"])
    assert r == {"path": "a.md", "line": 12, "find": "修繕 積立"}
    r = shellreg.parse_open_args(["--line=3", "--find=総会", "b.md"])
    assert r == {"path": "b.md", "line": 3, "find": "総会"}


def test_読めない行は無視し_パスは奪われない():
    assert shellreg.parse_open_args(["a.md", "--line", "x"])["line"] is None
    assert shellreg.parse_open_args(["a.md", "--line", "0"])["line"] is None
    assert shellreg.parse_open_args(["a.md", "--line"])["line"] is None
    assert shellreg.parse_open_args(["a.md", "--find"])["find"] is None
    assert shellreg.parse_open_args(["--line", "5", "a.md"])["path"] == "a.md"       # 値は、パスと取り違えない


def test_末尾が引用符のパスは_直す():
    assert shellreg.parse_open_args(['F:"'])["path"] == "F:\\"
