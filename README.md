# 货架视觉换灯复验台

## 本机运行

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m aislecheck demo
PYTHONPATH=src python3 -m aislecheck bench --pairs 300
PYTHONPATH=src python3 -m aislecheck fault-replay --attempts 12
```

## 工作台

```sh
export PYTHONPATH=src
python3 -m aislecheck paired fixtures/moved-mount.jsonl aisle
python3 -m aislecheck clocks fixtures/moved-mount.jsonl fixtures/timebases.json
python3 -m aislecheck kit shift aisle eye old active
python3 -m aislecheck reserve shift old recheck-one
python3 -m aislecheck open shift 7
python3 -m aislecheck return recheck-one fixtures/old-return.json
python3 -m aislecheck order recheck-one
```

`--state` 固定复验库的位置。用 `serve` 启动库的读取服务，`/routes` 列出入口。

## 可选容器

```sh
docker compose up --build
```
