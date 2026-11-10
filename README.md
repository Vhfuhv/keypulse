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
- 总览统计卡片
- 按范围自适应的输入趋势图（小时/天/月）
- 本周、本月、本年日排行与本年月度排行
- ANSI 87 键盘热力图
- 高频/低频按键排行
- 快捷键组合统计
- 特殊符号有限推断
- 系统托盘常驻
- 暂停/恢复统计
- 关闭窗口隐藏到托盘
- CSV/JSON 导出
- 数据保留周期设置
