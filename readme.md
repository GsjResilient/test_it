# SAT 求解器实验

`run.sh` 在同一组 DIMACS CNF 实例上运行 Kissat、pSAT-ATPG 或两者。`cal.py` 读取日志并输出逐实例统计和平均值。

```text
experiment/
├── data/                  # 输入 CNF 文件
├── kissat                 # Kissat 可执行文件
├── pSAT-ATPG              # pSAT-ATPG 可执行文件
├── run.sh
├── cal.py
└── results/
    ├── kissat/            # Kissat 日志
    └── pSAT-ATPG/         # pSAT-ATPG 日志
```

## 运行实验

把待测 `.cnf` 文件放到 `experiment/data/`，然后从项目根目录执行下面两条命令。

```bash
cd experiment
./run.sh
```

脚本遍历 `data/` 直属的 `.cnf` 文件。默认模式下，每个实例先交给 Kissat，再交给单线程 pSAT-ATPG，脚本会核对两边的 SAT 或 UNSAT 结论。

| 命令 | 行为 |
|---|---|
| `./run.sh both` | 与 `./run.sh` 相同，运行两个求解器并核对结论 |
| `./run.sh kissat` | 只运行 Kissat，日志写到 `results/kissat/` |
| `./run.sh pSAT-ATPG` | 只运行单线程 pSAT-ATPG，日志写到 `results/pSAT-ATPG/` |
| `./run.sh --help` | 显示用法 |

每次运行记录命令、求解器输出、实际耗时和退出码。遇到无效结果，或双求解器模式下结论不一致，脚本会报错退出。

例如，`data/Break_12_50.xml.cnf` 的日志分别写到 `results/kissat/Break_12_50.xml.log` 和 `results/pSAT-ATPG/Break_12_50.xml.log`。每次启动求解器时，脚本会清空对应的同名日志，并直接写入本次输出。求解失败或运行中断时，日志会保留本次已写入的内容。

## 统计实验结果

`cal.py` 支持 Python 2.7 和 Python 3.8，使用的模块均来自 Python 标准库。在 `experiment/` 下选择本机的解释器运行。

```bash
python2.7 cal.py results/kissat
python3.8 cal.py results/kissat
```

将 `results/kissat` 换成 `results/pSAT-ATPG` 即可统计 pSAT-ATPG。表格每个实例一行，包含求解结论、PAR-2、峰值 RSS（MiB）、决策、冲突、传播和重启次数。最后一行 `Average` 按列对已有数值取平均。日志缺少的指标显示为 `N/A`。

PAR-2 的默认计分时限为 5000 秒。实例在时限内得到 SAT 或 UNSAT 时，分数为实际耗时。超过时限或日志没有求解结论时，分数为两倍时限。下面用 `--timeout` 将计分时限设为 60 秒。

```bash
python3 cal.py results/kissat --timeout 60
python3 cal.py results/pSAT-ATPG --timeout 60
```

`--timeout` 用于读取日志后的计分。`run.sh` 会等待求解器退出，统计样本来自结果目录中已有的 `.log` 文件。两组结果对比时，请使用同一个计分时限。

两个求解器都会将搜索计数和峰值 RSS 写入日志。单独运行 Kissat 时，可以用 `./kissat -s data/Break_12_50.xml.cnf` 查看完整统计。`cal.py` 可以读取求解器以字节输出的 `c maximum-resident-set-size: ... bytes`，也可以读取同一轮实验的系统资源报告。系统报告可以写进 `.log`，或者保存为同目录、同名的 `.time` 文件，例如 `Break_12_50.xml.time`。

如果安装了 GNU `time`，可以用下面的命令单独测量耗时和峰值 RSS。把命令里的程序、参数和日志路径换成对应求解器即可。`cal.py` 会将 GNU `time -v` 报告中的峰值 RSS 从 KiB 换算为 MiB。

```bash
mkdir -p results/pSAT-ATPG
LC_ALL=C /usr/bin/time -v ./pSAT-ATPG --threads=1 data/Break_12_50.xml.cnf \
  > results/pSAT-ATPG/Break_12_50.xml.log 2>&1
python3 cal.py results/pSAT-ATPG
```
