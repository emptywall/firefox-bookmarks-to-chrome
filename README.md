# Firefox to Chrome Bookmarks

![Platform](https://img.shields.io/badge/platform-Windows-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-green)
![License](https://img.shields.io/badge/license-MIT-yellow)

Copy bookmarks from Firefox into Chrome's `Bookmarks` JSON file.

将 Firefox 书签导入 Chrome 的 `Bookmarks` JSON 文件。

This project supports two Firefox sources:

- `places.sqlite`
- exported bookmarks `HTML`

It is designed for local, one-way migration or refresh from Firefox to Chrome on Windows.

支持以下两种 Firefox 来源：

- `places.sqlite`
- 导出的书签 `HTML`

项目定位是 Windows 下的本地单向迁移或刷新，不是实时双向同步。

## Overview

- one-way import from Firefox to Chrome
- automatic backup before write
- supports direct Firefox database parsing
- supports Firefox HTML bookmark export

## 功能概览

- 从 Firefox 单向导入到 Chrome
- 写入前自动备份
- 支持直接读取 Firefox 数据库
- 支持读取 Firefox 导出的书签 HTML

## What it does

- reads bookmarks from Firefox
- maps Firefox bookmark data to Chrome's bookmark structure
- writes the result into Chrome's `Bookmarks` file
- creates an automatic backup before every write

## What it does not do

- live sync between browsers
- preserve every browser-specific metadata field
- support Chrome Sync conflict handling

## 不适用场景

- 浏览器之间的实时同步
- 完整保留所有浏览器私有元数据
- 处理 Chrome Sync 的远端冲突

## Requirements

- Windows
- Python 3.10 or newer
- Chrome must be fully closed before writing
- Firefox should be closed if you read directly from `places.sqlite`

## 环境要求

- Windows
- Python 3.10 及以上
- 写入前必须完全关闭 Chrome
- 如果直接读取 `places.sqlite`，建议同时关闭 Firefox

## Files

- `firefox_to_chrome.py`: CLI tool

## Quick start

Preview the detected Firefox bookmark tree without modifying Chrome:

```powershell
python .\firefox_to_chrome.py --dry-run --print-summary
```

Import Firefox bookmarks into a folder under Chrome's bookmark bar:

```powershell
python .\firefox_to_chrome.py --mode folder --folder-name "Firefox Sync"
```

Replace Chrome's bookmark bar with Firefox's toolbar content:

```powershell
python .\firefox_to_chrome.py --mode replace-bar
```

> Important:
> Running `python .\firefox_to_chrome.py` without `--mode replace-bar` does **not** replace Chrome's bookmark bar.
> The default mode is `folder`, which creates a separate folder in Chrome's bookmark bar and imports Firefox bookmarks into that folder.

## 快速开始

只预览 Firefox 书签摘要，不修改 Chrome：

```powershell
python .\firefox_to_chrome.py --dry-run --print-summary
```

把 Firefox 书签导入到 Chrome 书签栏下的一个文件夹：

```powershell
python .\firefox_to_chrome.py --mode folder --folder-name "Firefox Sync"
```

让 Chrome 书签栏尽量贴近 Firefox 工具栏内容：

```powershell
python .\firefox_to_chrome.py --mode replace-bar
```

> 重要：
> 直接运行 `python .\firefox_to_chrome.py` 并不会替换 Chrome 原生书签栏。
> 脚本默认使用 `folder` 模式，也就是会在 Chrome 书签栏下创建一个单独文件夹，再把 Firefox 书签导入进去。

## Input sources

Use the default Firefox profile automatically:

```powershell
python .\firefox_to_chrome.py --dry-run --print-summary
```

Use a specific Firefox database:

```powershell
python .\firefox_to_chrome.py --firefox-db "C:\Users\lenovo\AppData\Roaming\Mozilla\Firefox\Profiles\xxxx.default-release\places.sqlite" --dry-run --print-summary
```

Use a Firefox bookmarks HTML export:

```powershell
python .\firefox_to_chrome.py --firefox-html ".\bookmarks.html" --mode replace-bar
```

## 参数说明

```text
--firefox-db         指定 Firefox places.sqlite 路径
--firefox-html       指定 Firefox 导出的书签 HTML
--chrome-bookmarks   指定 Chrome Bookmarks 文件路径
--mode               folder 或 replace-bar
--folder-name        folder 模式下导入文件夹名称
--print-summary      输出解析后的书签统计
--dry-run            只解析，不写入 Chrome
```

## Output modes

`folder`

- safer default
- imports Firefox toolbar bookmarks into a single folder in Chrome's bookmark bar
- keeps Chrome's existing bookmark bar entries
- this is the default behavior when `--mode` is omitted

`replace-bar`

- replaces Chrome's `bookmark_bar` contents with Firefox toolbar bookmarks
- best option when you want Chrome's bookmark bar to closely match Firefox
- higher risk because existing bookmark bar entries are overwritten

## 输出模式

`folder`

- 更安全的默认模式
- 将 Firefox 工具栏书签导入到 Chrome 书签栏下的单独文件夹
- 保留 Chrome 当前书签栏内容
- 省略 `--mode` 时默认就是这个模式

`replace-bar`

- 直接替换 Chrome 的 `bookmark_bar`
- 更接近 Firefox 工具栏的视觉结果
- 会覆盖 Chrome 当前书签栏内容，风险更高

## Chrome path

Default Chrome bookmarks path:

```text
C:\Users\lenovo\AppData\Local\Google\Chrome\User Data\Default\Bookmarks
```

Use a custom Chrome profile:

```powershell
python .\firefox_to_chrome.py --chrome-bookmarks "C:\Users\lenovo\AppData\Local\Google\Chrome\User Data\Profile 2\Bookmarks" --mode replace-bar
```

## Backup and restore

Before writing, the script creates a backup next to Chrome's `Bookmarks` file:

```text
Bookmarks.bak_YYYYMMDD_HHMMSS
```

To restore:

1. Close Chrome.
2. Rename the backup file back to `Bookmarks`.
3. Start Chrome again.

## 安全说明

- Chrome 运行中时，可能会覆盖你的手动文件修改。
- 这个工具适合单向导入，不适合双向同步。
- 如果开启了 Chrome Sync，云端状态后续可能再次改写本地结果。

## Notes

- Chrome may overwrite manual file changes if it is still running.
- This tool is intended for one-way import, not two-way sync.
- If Chrome Sync is enabled, remote changes may later affect the local file.

## Publishing Notes

- README is written for a simple single-file utility repository.
- No third-party dependencies are required.
- If you later add screenshots, place them under `assets/` and reference them here.

## License

Add a license before publishing if you want others to reuse the project.
