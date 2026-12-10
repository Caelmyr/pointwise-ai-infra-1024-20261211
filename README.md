# 货架视觉换灯复验台

## 本机运行

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m aislecheck demo
PYTHONPATH=src python3 -m aislecheck bench --pairs 300
PYTHONPATH=src python3 -m aislecheck fault-replay --attempts 12
```

## 换灯移位的时钟归一净变化诊断

换灯同时移动了相机安装位、设备时钟重新计零时，旧 `paired` 只按样本序号比较同一通道，
无法区分环境共同变化、模型自身变化和错代色卡。新的 `net-change` 沿用采样与时钟表接口：

- 先用 `timebases.json` 把原始 `tick` 投影到统一时标（`tick + offset`，且必须落在锚点区间）；
- 只在同一 `rack/camera/mount/phase/sequence` 内，把 `model` 观测与**不同来源**的 `chart`
  色卡读数配对；
- 只接受归一后相距至多 `--max-gap`（默认 2）个统一时标单位的**唯一**候选；
- 多解、无候选、时钟无锚点/越界、来源不独立一律保留为不可判（`unattributed`），不产出配对；
- 净变化 = 后段（after）`(model.response - chart.response)` 均值减去前段（before）同值，
  并同时给出模型原始变化与独立色卡变化供核验；
- 复用序号但属于另一时钟代的孤立旧色卡会标记为 `wrong-generation-old-card` 并排除。

```sh
export PYTHONPATH=src
python3 -m aislecheck net-change fixtures/moved-mount.jsonl  fixtures/timebases.json --rack aisle
python3 -m aislecheck net-change fixtures/moved-model.jsonl fixtures/timebases.json --rack aisle
```

两份输入的模型通道变化都是 `+12`；排除 `cardclock/3`（统一时标 2604）的错代旧色卡后：

| 输入 | 模型变化 | 独立色卡变化 | 模型相对色卡净变化 | 结论 |
| --- | --- | --- | --- | --- |
| `moved-mount.jsonl` | `12` | `12`（cardclock/2, 112） | `0` | 上升由灯具/环境共同变化解释 |
| `moved-model.jsonl` | `12` | `4`（cardclock/2, 104） | `8` | 模型自身相对独立色卡正漂移 |

输出的 `options` 给出两条互斥承诺及其预约绑定坐标（位置 / 时钟代 / 独立来源 / 序号）：

- `historical` → `historical-comparability`：在仍有安装条件的旧机械位置 `old` 完成历史
  可比性复验，绑定 `cardclock/1/meter/seq7`（对应 `fixtures/old-return.json`）；现用位置仍缺认证。
- `active` → `active-certification`：给已投运的新位置 `active` 补现行认证，绑定
  `cardclock/2/meter/seq7`（对应 `fixtures/active-return.json`）；旧位置趋势还需补证。

## 工作台：一个明确选择，一条封签，一个位置

`--state` 固定复验库目录（含 `field-access.sqlite` 与 `workshop.sqlite`），不同目录互相独立；
每条 CLI 调用都是新进程，持久化在磁盘上，可随时重启后读回。

诊断后可一步完成「登记许可 → 预留位置 → 按承诺绑定证据坐标开单」：

```sh
python3 -m aislecheck --state state-shift schedule \
  fixtures/moved-mount.jsonl fixtures/timebases.json \
  --kit shift --rack aisle --camera eye \
  --previous old --active active \
  --order recheck-one --choice historical
```

也可以沿用原工单接口分步操作，并在 `open` 时把诊断给出的预约坐标绑定到工单
（收件端据此校验位置、时钟代和独立来源）：

```sh
python3 -m aislecheck --state state-shift kit shift aisle eye old active
python3 -m aislecheck --state state-shift reserve shift old recheck-one
python3 -m aislecheck --state state-shift open shift 7 \
  --promise historical-comparability \
  --expected-clock cardclock --expected-epoch 1 --expected-source meter
```

一个换灯工单/封签只能绑定一个位置：`reserve` 一旦为某 kit 预留，重复预留另一位置或另一
预约号都会被拒绝（`kit seal already committed to an appointment`），`work.kit` 也有唯一约束。

## 命令级验证（含重启与错件/正件）

`scripts/verify_shift_flow.py` 以真实子进程运行完整链路并逐项断言（44 项检查）：

1. 对两份采样与 `fixtures/timebases.json` 复现净变化 `0` vs `8`，并识别 `cardclock/3`
   错代旧色卡；
2. 完成 `historical` 预约后重启进程，先投送**另一位置**的合法证书 `fixtures/active-return.json`：
   收件端以「预约闸门」拒绝（位置 `active != old`、时钟代 `cardclock/2 != cardclock/1`），
   同一工单读回仍为 `open`、无证书；
3. 再投送实际预约位置的 `fixtures/old-return.json`：工单关闭，`order` 可重复读回，
   `promise=historical-comparability` 与证书 `old-card/old/cardclock/1/meter` 一致；
4. 同一工作台用第二个 kit/state 反向验证 `active` 选择：`old-return` 被拒、`active-return` 关闭；
5. 验证封签不能改绑另一位置、`outstanding` 清空、`permit` 读回承诺位置。

```sh
python3 scripts/verify_shift_flow.py /tmp/aisle-shift-verify
```

常规同位置的 `demo`（`kit-demo` 的 previous=active=old，回件 `old-return.json`）
无需新绑定参数即可保持关闭工单：

```sh
PYTHONPATH=src python3 -m aislecheck demo
```

## 其余接口

`--state` 是全局参数，须放在子命令之前：

```sh
python3 -m aislecheck paired fixtures/moved-mount.jsonl aisle
python3 -m aislecheck clocks fixtures/moved-mount.jsonl fixtures/timebases.json
python3 -m aislecheck --state state-shift return recheck-one fixtures/old-return.json
python3 -m aislecheck --state state-shift order recheck-one
python3 -m aislecheck --state state-shift permit shift
python3 -m aislecheck --state state-shift outstanding
```

用 `serve` 启动库的读取服务，`/routes` 列出入口（`/order`、`/permit`、`/outstanding`、
`/operations`、`/healthz`）。
