# Shimo Export Toolkit

一个用于 **石墨文档批量导出、增量同步与本地整理** 的自动化工具箱。

这个项目最初来自个人长期日记的批量备份需求，但它的目标并不局限于“日记”。

你可以把它用于：

- 日记
- 文章原稿
- 小说章节
- 学习笔记
- 工作资料
- 会议记录
- 个人知识库
- 其他保存在石墨文档文件夹中的内容

---

## 项目目标

给定一个石墨文档文件夹，自动完成：

```text
石墨文件夹
  ↓
扫描全部文档
  ↓
批量导出
  ↓
记录已下载内容
  ↓
下次只同步新增或更新内容
```

当前已经跑通的核心能力：

- 扫描石墨文件夹中的大量文档
- 处理石墨的虚拟滚动列表
- 批量发现文档链接
- 使用石墨官方导出入口下载 Word
- 支持增量同步
- 支持断点式长期使用

---

## 导出格式

当前稳定版本：

- ✅ Word

计划继续支持：

- ⏳ PDF
- ⏳ Markdown
- ⏳ 图片

石墨当前导出菜单中可见的格式包括 Word、PDF、Markdown 和图片，因此后续会逐步把这些格式统一到同一套批量导出流程中。

---

## 适用场景

### 场景 1：批量备份文章原稿

例如你的石墨文件夹叫：

```text
原稿
```

里面保存了数百篇文章。

工具可以扫描整个文件夹并批量导出到本地。

---

### 场景 2：长期日记备份

例如你的石墨文件夹叫：

```text
日记
```

工具可以持续同步新增日记，不需要每次手动复制链接。

---

### 场景 3：个人知识库迁移

把长期保存在石墨中的文档批量导出到本地，再交给其他知识库、AI 工具或本地分析程序继续处理。

---

## 当前项目结构

```text
shimo-export-toolkit/
├─ README.md
├─ .gitignore
├─ docs/
│  ├─ 工具使用说明_中文版.txt
│  └─ GitHub上传前安全检查.txt
└─ tools/
   └─ shimo_export/
      ├─ export_shimo_diary_to_word.py
      ├─ export_shimo_diary_to_word_folder_sync_v5.py
      │
      ├─ count_diary_stats_auto.py
      ├─ build_personal_diary_kb.py
      ├─ prepare_diary_analysis_batches.py
      ├─ run_codex_full_diary_analysis_final_v3.py
      │
      └─ 对应的 Windows BAT 启动脚本
```

> 说明：目前核心导出脚本仍保留历史文件名中的 `diary`。
> 后续会在不破坏稳定功能的前提下，逐步重构为更通用的 `document` / `folder` 命名。

---

## 两层设计

这个项目以后会分成两层。

### 第一层：通用石墨批量导出

面向所有用户。

目标：

```text
指定石墨文件夹
↓
扫描文档
↓
选择导出格式
↓
批量导出
↓
增量同步
```

计划支持：

```text
Word
PDF
Markdown
图片
```

---

### 第二层：个人日记 AI 分析案例

这是本项目的一个真实应用案例，不是项目本身的唯一用途。

流程：

```text
石墨日记
↓
批量导出 Word
↓
统计字数和图片
↓
构建本地个人知识库
↓
按月份整理
↓
Codex 分块分析
↓
月度总结
↓
年度总结
↓
长期个人成长模型
↓
Cola-ready 资料包
```

相关脚本目前也保留在 `tools/shimo_export/` 中。

后续计划把这一部分整理到：

```text
examples/personal_diary_ai/
```

这样通用导出工具和个人日记案例会更加清晰。

---

## 隐私与安全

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
- API Key
- Token
- Base64 Key
- Cola-ready 私人资料包

---

## 当前推荐使用方式

### 石墨批量导出

当前核心脚本：

```text
tools/shimo_export/export_shimo_diary_to_word_folder_sync_v5.py
```

它目前已经能够稳定完成 Word 批量同步。

---

## 路线图

### 阶段 1：稳定 Word 批量导出

- [x] 扫描石墨文件夹
- [x] 处理虚拟滚动列表
- [x] 批量发现文档
- [x] 官方 Word 下载
- [x] 增量同步
- [x] 跳过已成功下载内容

### 阶段 2：通用化

- [ ] 将 `diary` 命名重构为 `document`
- [ ] 支持任意石墨文件夹
- [ ] 统一配置文件
- [ ] 提供更清晰的中文一键启动入口

### 阶段 3：多格式导出

- [ ] PDF
- [ ] Markdown
- [ ] 图片

### 阶段 4：示例与扩展

- [ ] 个人日记 AI 分析案例
- [ ] 文章原稿批量备份案例
- [ ] 本地知识库整理案例

---

## 为什么做这个项目

大量长期内容保存在在线文档平台后，真正麻烦的往往不是“写”，而是：

- 如何完整备份
- 如何避免重复下载
- 如何持续同步新增内容
- 如何迁移到其他工具
- 如何让 AI 在本地资料基础上继续工作

这个项目希望把这些重复、机械的步骤变成一套可以长期复用的自动化流程。

## 多格式导出（`feature/multi-format`）

新的统一入口在 `shimo_export/export_shimo_documents.py`，保留原有 V5 Word
稳定脚本不变，并复用它的登录 Profile、文件夹虚拟列表扫描和官方菜单定位逻辑。

### Windows 一键运行

1. 首次使用双击 `安装运行环境_Windows.cmd`。
2. 双击 `一键导出石墨文档.cmd`。
3. 粘贴石墨文件夹链接，选择 Word、PDF、Markdown、图片或全部格式。
4. 选择增量、日期截止、日期范围、强制全量或只扫描模式。

下载文件和状态分别保存：

```text
exports/Word/        backup/word.json
exports/PDF/         backup/pdf.json
exports/Markdown/    backup/markdown.json
exports/Images/      backup/image.json
```

每种格式独立判断是否成功备份；只有“强制重新同步全部”会忽略已有状态。
图片导出不预设扩展名，会保留石墨提供的 `suggested_filename`。

### 命令行

```bash
python shimo_export/export_shimo_documents.py \
  --folder-url "你的石墨文件夹链接" \
  --format all --mode new --headed
```

日期模式示例：

```bash
# 截止日期（已备份格式仍会跳过）
python shimo_export/export_shimo_documents.py --folder-url "链接" \
  --format pdf --mode range --end 2026-07-31

# 指定日期范围
python shimo_export/export_shimo_documents.py --folder-url "链接" \
  --format markdown --mode range --start 2026-07-01 --end 2026-07-31

# 只扫描，不下载
python shimo_export/export_shimo_documents.py --folder-url "链接" --mode scan
```

> PDF、Markdown 和图片菜单需要使用者登录自己的石墨账号做实际 Smoke Test；
> 自动化测试只验证本地参数、日期、路径和分格式备份逻辑，不会声称真实下载已成功。
