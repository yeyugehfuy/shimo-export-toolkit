# Personal Diary AI Pipeline

一套用于长期个人日记整理与 AI 分层分析的自动化流水线。

## 核心流程

```text
石墨日记
→ 批量下载官方 Word
→ 统计字数和图片
→ 构建个人日记知识库
→ 按月份准备分析资料
→ Codex 分块分析
→ 月度总结
→ 年度总结
→ 长期个人成长模型
→ Cola-ready 资料包
```

## 核心程序

位于：

```text
tools/shimo_export/
```

主要文件：

- `export_shimo_diary_to_word_folder_sync_v5.py`：石墨文件夹批量同步
- `export_shimo_diary_to_word.py`：单篇 Word 下载
- `count_diary_stats_auto.py`：统计日记字数和图片
- `build_personal_diary_kb.py`：构建个人日记知识库
- `prepare_diary_analysis_batches.py`：按月份准备分析资料
- `run_codex_full_diary_analysis_final_v3.py`：Codex 全量分析与断点续跑

对应 `.bat` 文件用于 Windows 双击运行。

## 隐私原则

本仓库只保存：

- 程序代码
- BAT 启动脚本
- 使用说明
- `.gitignore`

以下内容只保存在本地，不上传 GitHub：

- 真实日记
- Word 导出文件
- 图片
- `personal_diary_kb`
- `personal_diary_analysis`
- `personal_kb_backup`
- 浏览器登录资料
- API Key / Token / Base64 Key
- Cola-ready 私人资料包

## 以后新增日记

推荐顺序：

```text
1. 石墨批量同步
2. run_build_personal_diary_kb.bat
3. run_prepare_diary_analysis_batches.bat
4. run_codex_full_diary_analysis_final_v3.bat
```

程序支持断点续跑，已经成功生成的分析结果会跳过。
