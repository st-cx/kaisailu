# 开赛路 · Kaisailu

一款给大学生用的 Windows 本机备赛助手。把公开通知、个人条件、手里的作品和本周空闲时间放在一起，帮你判断一场比赛是否值得准备。

[下载 Windows x64 版](https://github.com/st-cx/kaisailu/releases/latest) · [使用说明](使用说明.md) · [非商业许可](LICENSE) · [第三方声明](NOTICE)

![开赛路首页，演示档案](docs/preview.png)

> 截图使用独立的演示档案。报名时段、资格和规则随公告变化。新档案没有已确认的报名机会，首次核实来源后才会出现有依据的判断。

<details>
<summary>查看画报主题</summary>

![画报主题，演示档案](docs/folio.png)

</details>

右上角的太阳和月亮可以切换「暗房」和「画报」。在 **设置 → 外观** 里可以为比赛选封面，应用只保存本机预览。参见[界面设计参考](docs/设计参考.md)。

## 从发现比赛到交件

1. **填好档案。** 选择学校、学历、年级、专业和兴趣，填每周可用时间、考试周和可做事的时段。没有把握的条件可以留空。
2. **看参赛判断。** 区分校内选拔、赛区、全国阶段和作品征集。核对原文、队伍人数、指导老师、费用与截止时区。仅给日期时，截止日当天不再自动推荐。
3. **看看现成项目。** 手动录入作品摘要，或选择一份本机 JSON 目录预览。摄影赛要有照片，开发赛要看新作品要求，算法赛只能把旧代码当训练材料。入围、授权与曾经参赛各自核对。
4. **加入备赛。** 选择参考作品和个人节点。对照可用时间生成七日计划，从评分细则和往届公开作品提取练习重点。可以导出日历。
5. **有变化时重排。** 新公告和补充材料会保留版本。查看变化原句、可能影响的任务和资格，再决定是否更新计划。记录时间不够、已提交、入围等结果，用于调整以后的推荐。

### 本机提醒

每天至多新增一个已经查过本届规则、匹配现有作品、时间够用的推荐。同一届同一场次不会重复提醒。加入计划后改看任务和规则变动，来源失效或报名截止后停止沿用旧结论。可在设置中分别关闭推荐、新公告、桌面提醒或修改免打扰时段。

## 为什么会显示“待核”

后台分别记录任务执行、公开网页读取、通知提取、当届规则核验和个人自查。首页使用后两项判断报名机会。即使网页能打开，也可能只有往届名单、征题通知或需要登录的报名系统。某个来源核验失败、规则冲突、超过 30 小时未复核时，旧记录只作准备参考。人工确认的本校通知会单独标记。

重点赛道有专用核验逻辑。其他学校和未适配赛事可以添加公开来源，也可以导入有权使用的 TXT、Markdown、PDF、DOCX。扫描件、复杂表格和动态页面可能需要补充文字。目录无法涵盖所有比赛，最终报名结果以本人在学校或组委会的实际操作为准。

## 安装与隐私

- Windows 10 或 11 x64。安装包和 ZIP 均自带 Python，窗口使用本机浏览器。发行包未做 Authenticode 签名，请从本仓库的 Releases 获取文件并核对 SHA-256。
- 运行安装程序，或将 ZIP 完整解压后打开 **Kaisailu / 开赛路.exe**。默认使用当前 Windows 账户的 `%LOCALAPPDATA%\Kaisailu\数据`。需要独立档案时，在首次启动前于可写的程序目录放一个空的 `portable.ini`。
- 程序只监听 IPv4 回环地址。搜索和项目匹配在本机运行。后台低优先级读取公开赛事来源，带缓存、退避、流量上限及电池、全屏、CPU 避让。托盘退出后暂停采集和推送。开机启动默认关闭。
- 全新安装默认关闭 AI。可在设置里填写兼容 Responses 或 Chat Completions 的接口，分别覆盖发现、提取和分析路由。Magpie 用户可在网关创建 `group/kaisailu`，之后只在 Magpie 调整该组的成员及优先级。
- 开启模型后，选中的公开资料、手动提问和单次同意发送的材料可能经由网关转交第三方。请检查费用和数据去向。模型不能决定个人资格、修改报名截止或代表你提交。
- 自填密钥用 Windows DPAPI 保护。其余资料、备份、通知及导出的日历应按私人文件管理。分享时请使用干净的发行包。

## 从源码运行

使用 Windows x64、CPython 3.13 和 PowerShell。构建安装包需要系统的 .NET Framework 4.x C# 编译器。发布构建使用 Python 3.13.6，依赖版本见 [requirements.txt](requirements.txt)。

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests
.\.venv\Scripts\python.exe -B -X utf8 app/desktop.py --dev --data var/dev --port 18821
~~~

需要隔离检查时，在启动命令后加 `--offline --no-notify --no-tray --background` 并使用新的档案目录。开发模式下可在本机浏览器访问所选端口。测试中的赛事和模型响应为隔离样本，不需要账户或真实模型费用。

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 tools/build.py release120 --package
~~~

每次构建使用新的英文目录名。构建程序按允许的文件类型打包程序、公共资料、系统运行库与协议，输出到 `交付`。不应将整个工程目录或个人档案压缩发布。

## 代码导航

| 模块 | 内容 |
| --- | --- |
| `app/intake.py`、`app/adapters/` | 公告解析、不同届次的证据核验与变更 |
| `app/core/` | 参赛条件、确认问题、项目匹配、阶段日程和规则差异 |
| `app/board.py`、`app/portfolio.py` | 推荐排序、作品摘要与时间预算 |
| `app/supervisor.py`、`app/analysis_queue.py` | 后台任务、资源约束、提醒和模型额度 |
| `app/appearance.py`、`app/web/album.js` | 双主题偏好、本机预览的处理与校验 |
| `app/web/`、`native/` | 界面、Windows 启动器和安装程序 |
| `app/resources/`、`tests/` | 公共资料索引、历史来源复核和离线测试 |

提交问题时，附上可公开的公告链接、赛道、预期和实际判断即可。请勿上传带身份信息的截图、数据库、密钥、个人简历或作品原件。

## 许可

原创代码和界面按 [PolyForm Noncommercial 1.0.0](LICENSE) 提供源码。非商业使用、修改与再分发须遵守许可及 [NOTICE](NOTICE)。第三方运行库、作品、赛事名称、公告和网站各自适用原有的权利与条款。本项目与学校和赛事主办方没有隶属或授权关系。

Source-available under the PolyForm Noncommercial License 1.0.0. Commercial use of the original software requires separate permission.
