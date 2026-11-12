# KeyPulse

KeyPulse 是一个本地按键频次统计桌面软件。1.0 版本面向 Windows，使用 Python、PySide6、SQLite 和 pynput 实现。

## 运行

推荐使用 Python 3.13。当前项目已创建 `.venv` 虚拟环境。

```powershell
.\.venv\Scripts\python.exe -m app.main
```

或直接运行：

```powershell
.\run_keypulse.ps1
```

同一用户只会运行一个实例，再次启动会直接唤出已运行的窗口。

## 测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -t .
```

## 数据位置

默认数据目录：

```text
%LOCALAPPDATA%\KeyPulse
```

其中包含：

- `keypulse.sqlite3`
- `settings.json`

## 隐私边界

软件只保存按分钟聚合后的按键频次、快捷键频次和有限特殊符号推断。

不会保存：

- 实际输入文本
- 窗口标题
- 应用名称
- 网页标题
- 剪贴板内容

## 当前功能

- Windows 全局按键监听
- 按分钟聚合写入 SQLite
- 今日/本周/本月/本年范围切换
- 侧边导航：总览 / 分析 / 按键 / 设置
- 总览：总按键数（含环比）、活跃时长、按键种类、删除率；柱状趋势图（小时/天/月）；本期之最；按键构成
- 分析：年度输入日历、最活跃的日子（本周/本月/本年）、月度对比
- 按键：ANSI 87 键盘热力图、按键排行（最常用/最少用）、快捷键排行、特殊符号有限推断
- 浅色/深色/跟随系统主题，9 种预设强调色 + 自定义颜色
- 系统托盘常驻
- 暂停/继续记录；可设置启动后是否自动开始记录
- 关闭窗口时最小化到托盘（可关闭）
- CSV/JSON 导出
- 数据保留时长设置
