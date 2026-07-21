# 通用石墨导出核心

这里放置 Shimo Export Toolkit 的通用导出程序。

## 当前核心脚本

### `export_shimo_diary_to_word_folder_sync_v5.py`

当前最稳定的石墨文件夹批量同步版本。

已实现：

- 扫描石墨文件夹
- 处理虚拟滚动列表
- 批量发现文档链接
- 使用石墨官方导出入口下载 Word
- 增量同步
- 跳过已成功下载内容

虽然文件名仍带有 `diary`，实际用途并不局限于日记。后续会在充分测试后改成更通用的命名。

### `export_shimo_diary_to_word.py`

单篇石墨文档 Word 导出与补漏工具。

### `export_shimo_documents.py`（多格式开发版）

支持 `--format word|pdf|markdown|image|all`。各格式分别使用
`backup/word.json`、`backup/pdf.json`、`backup/markdown.json`、
`backup/image.json`，输出到 `exports/Word`、`exports/PDF`、
`exports/Markdown`、`exports/Images`。

真实测试状态（2026-07-20）：

- PDF：已在 Windows 和真实石墨账号中 Smoke Test 成功
- Word：稳定 V5 版本曾经真实测试成功
- Markdown：已在 Windows 和真实石墨账号中 Smoke Test 成功
- 图片：已在 Windows 和真实石墨账号中 Smoke Test 成功
- 全部格式：尚未真实测试

单篇冒烟测试可追加 `--limit 1 --debug`。
Windows 启动器是纯 ASCII，仅负责启动
`export_shimo_documents.py --interactive --headed`；文件夹、格式以及新增、
截止日期、日期范围、强制重新下载或仅扫描等中文交互全部由 Python 完成。
附加的 `--limit 1 --debug` 等 Smoke Test 参数会继续透传给 Python。

## 后续计划

统一成更通用的接口，例如：

```text
folder_url + export_format + sync_mode
```

计划支持：

- Word
- PDF
- Markdown
- 图片
