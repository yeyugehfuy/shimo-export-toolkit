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
