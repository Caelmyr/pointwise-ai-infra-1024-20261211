# 观测格式与复验操作

相机记录为 JSONL。每条记录含 `rack`, `camera`, `mount`, `phase`, `channel`, `source`, `clock`, `epoch`, `tick`, `sequence` 和 `response`。一组时钟锚点只对其中定义的时钟、代和闭区间有效。`clock-diff` 显示两份时钟表的变更位置。

`kit` 登记施工路线的两种许可位置。`reserve` 按预约号固定一个位置，`open` 为已保留的位置指定复验采样号。回件需带足 `return`, `mount`, `clock`, `epoch`, `source`, `inspector`, `rack`, `camera` 和 `sequence`。

工作台可回查采样摘要、施工许可、待接收工单和已存回件。`--state` 指定磁盘目录，两套工作台可独立运行。
