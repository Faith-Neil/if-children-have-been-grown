# 为什么有这个文件：提供与业务事实无关的确定性文本规范化工具。
# 它解决什么问题：PDF 抽取汉字间多余空格会污染条款清洗、目录挂载与 RAG Query，必须先折叠；英文与数字间距不能误伤。

from __future__ import annotations

import re

# 只在两侧都是 CJK 汉字时折叠半角/全角空格。英文单词间、数字与英文间的空格保留。
_CJK_SPACE = re.compile(r"(?<=[\u4e00-\u9fff])[ \t\u3000]+(?=[\u4e00-\u9fff])")


def collapse_cjk_spaces(text: str) -> str:
    """折叠中文字符之间夹杂的空格：`高 效→高效`、`严 重→严重`。

    本函数刻意不全局压缩空白，避免破坏英文短语（如 `Oracle Database`）与
    数字/英文单位间距（如 `7 x 24`）。多行结构、缩进与 Markdown 语法保持不变。
    """
    return _CJK_SPACE.sub("", str(text or ""))
