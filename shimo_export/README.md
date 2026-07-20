# 通用石墨导出核心

## 推荐入口

`export_shimo_documents.py` 是 Word、PDF、Markdown、图片及全部格式的统一入口。
它直接复用稳定 V5 的登录状态、文件夹扫描、虚拟滚动和官方下载菜单逻辑。
每种格式使用 `exports/<格式>/` 和 `backup/<格式>.json` 独立保存文件与状态。

## 稳定 Word 核心

`export_shimo_diary_to_word_folder_sync_v5.py` 是经过实际验证的 Word 稳定版本，
继续保留，未被多格式入口替换或删除。`export_shimo_diary_to_word.py` 是单篇补漏工具。

## 使用

在项目根目录双击 `一键导出石墨文档.cmd`，或运行：

```bash
python shimo_export/export_shimo_documents.py --folder-url "链接" --format all --mode new
```

支持的 `--format`：`word`、`pdf`、`markdown`、`image`、`all`。
支持的 `--mode`：`new`、`range`、`force`、`scan`。
