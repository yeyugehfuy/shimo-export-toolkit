# Personal Diary AI Example

这是 Shimo Export Toolkit 的一个真实应用案例。

它展示如何把批量导出的石墨日记继续加工成 AI 可使用的长期个人知识库。

## 推荐流程

```text
1. 先使用通用石墨导出工具同步日记
2. run_diary_stats_auto.bat
3. run_build_personal_diary_kb.bat
4. run_prepare_diary_analysis_batches.bat
5. run_codex_full_diary_analysis_final_v3.bat
```

## 文件说明

- `count_diary_stats_auto.py`
  统计 Word 数量、字符数和图片数。

- `build_personal_diary_kb.py`
  把 Word 日记转换成个人知识库。

- `prepare_diary_analysis_batches.py`
  按月份整理 AI 分析输入。

- `run_codex_full_diary_analysis_final_v3.py`
  用 Codex 完成分块、月度、年度和长期个人成长模型分析，支持断点续跑。

对应 `.bat` 文件用于 Windows 双击运行。

## 隐私

此目录只保存程序，不保存真实日记、AI 分析结果或私人资料。
