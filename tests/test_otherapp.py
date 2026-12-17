import os
import sys


import otherapp


def test_並びのフォルダーを探す(tmp_path):
    viewer = tmp_path / "MarkdownViewer"; viewer.mkdir()
    editor = tmp_path / "MarkdownEditor"; editor.mkdir()
    assert otherapp.find("MarkdownEditor.exe", str(viewer)) is None
    (editor / "MarkdownEditor.exe").write_bytes(b"x")
    assert otherapp.find("MarkdownEditor.exe", str(viewer)) == str(editor / "MarkdownEditor.exe")
    (viewer / "MarkdownEditor.exe").write_bytes(b"x")                                        # 同じフォルダーが先
    assert otherapp.find("MarkdownEditor.exe", str(viewer)) == str(viewer / "MarkdownEditor.exe")


def test_開発の並び_dist(tmp_path):
    viewer = tmp_path / "MarkdownViewer"; viewer.mkdir()
    d = tmp_path / "MarkdownEditor" / "dist"; d.mkdir(parents=True)
    (d / "MarkdownEditor.exe").write_bytes(b"x")
    assert otherapp.find("MarkdownEditor.exe", str(viewer)) == str(d / "MarkdownEditor.exe")


def test_見つからないときは_案内し_起動しない(tmp_path):
    f = tmp_path / "a.md"; f.write_text("x", encoding="utf-8")
    r = otherapp.launch("MarkdownEditor.exe", str(f), str(tmp_path / "MarkdownViewer"), "Editor")
    assert "見つかりません" in r["error"] and "MarkdownEditor" in r["error"]
    assert otherapp.launch("MarkdownEditor.exe", str(tmp_path / "無い.md"))["error"]
