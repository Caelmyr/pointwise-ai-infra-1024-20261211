# 观测格式与复验操作

相机记录为 JSONL。每条记录含 `rack`, `camera`, `mount`, `phase`, `channel`, `source`, `clock`, `epoch`, `tick`, `sequence` 和 `response`。一组时钟锚点只对其中定义的时钟、代和闭区间有效。`clock-diff` 显示两份时钟表的变更位置。

`net-change <采样> <时钟表> [--rack R] [--camera C] [--max-gap 2]` 先按时钟表把原始时标归一为统一时标，再在同一 `rack/camera/mount/phase/sequence` 内把 `model` 观测与来源不同的 `chart` 色卡读数配对；只采用归一后距离不超过 `--max-gap` 的唯一候选，多解、无候选或时钟资料不足一律输出 `unattributed` 不可判项。结果给出每对的统一时标、间距、`model-response - chart-response` 残差，以及前后两段残差均值之差（`net_residual_change_exact`）和模型/色卡各自的变化量；复用序号但时钟代不同的孤立旧色卡标记为 `wrong-generation-old-card`，计入不能归因样本。`options` 列出 `historical`（旧机械位、before 腿坐标）与 `active`（新位、after 腿坐标）两条互斥承诺及其绑定的 `mount/clock/epoch/source/sequence`。

`schedule <采样> <时钟表> --kit K --order O --choice {historical,active} [--sequence N] ...` 一次完成诊断、`kit` 登记、按所选选项的位置 `reserve` 和带承诺坐标的 `open`；`open` 也支持显式 `--promise/--expected-clock/--expected-epoch/--expected-source`。

`kit` 登记施工路线的两种许可位置。`reserve` 按预约号固定一个位置；一个 kit 的封签只能绑定一个位置与一个预约，重复改绑被拒绝。`open` 为已保留的位置指定复验采样号，并把预约的位置、时钟代（`clock+epoch`）和独立来源持久化到工单。回件需带足 `return`, `mount`, `clock`, `epoch`, `source`, `inspector`, `rack`, `camera` 和 `sequence`。

收件端 `return` 除校验 `rack/camera/sequence` 外，还必须逐项比对原预约的 `reserved_mount`、`expected_clock/expected_epoch` 与 `expected_source`；任一不符都拒绝落件、不关闭工单并返回命令码 2，错误信息列出全部不一致条件。同一张证书重复回件幂等；同一 `return` id 不得移到另一工单。

工作台可回查采样摘要、施工许可、待接收工单和已存回件。`--state` 指定磁盘目录，两套工作台可独立运行；每次 CLI 调用都是新进程，SQLite 文件即重启后的同一工单。`scripts/verify_shift_flow.py` 以子进程复现两份采样的诊断区别并执行「重启 → 另一位置合法证书被拒 → 实际位置证书关闭 → 读回」的命令级验证。
