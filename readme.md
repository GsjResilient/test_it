# SAT 求解器实验

`run.sh` 在同一组 DIMACS CNF 实例上运行 Kissat 和 pSAT-ATPG。`cal.py` 读取日志并输出逐实例统计和平均值。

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

脚本遍历 `data/` 直属的 `.cnf` 文件。每个实例先交给 Kissat，再交给单线程 pSAT-ATPG。每次运行记录命令、求解器输出、实际耗时和退出码。脚本核对两边的 SAT 或 UNSAT 结论，遇到无效结果或结论不一致时会报错退出。

例如，`data/Break_12_50.xml.cnf` 的日志分别写到 `results/kissat/Break_12_50.xml.log` 和 `results/pSAT-ATPG/Break_12_50.xml.log`。再次运行时，每份日志通过检查后会覆盖对应的同名文件。

## 统计实验结果

在 `experiment/` 下用 Python 3.8 或更新版本执行以下命令。

```bash
python3 cal.py results/kissat
python3 cal.py results/pSAT-ATPG
```

表格每个实例一行，包含求解结论、PAR-2、峰值 RSS（MiB）、决策、冲突、传播和重启次数。最后一行 `Average` 按列对已有数值取平均。日志缺少的指标显示为 `N/A`。

PAR-2 的默认计分时限为 5000 秒。实例在时限内得到 SAT 或 UNSAT 时，分数为实际耗时。超过时限或日志没有求解结论时，分数为两倍时限。下面用 `--timeout` 将计分时限设为 60 秒。

```bash
python3 cal.py results/kissat --timeout 60
python3 cal.py results/pSAT-ATPG --timeout 60
```

`--timeout` 用于读取日志后的计分。`run.sh` 会等待求解器退出，统计样本来自结果目录中已有的 `.log` 文件。两组结果对比时，请使用同一个计分时限。

`cal.py` 会读取与日志同目录、同名的 `.time` 文件，例如 `Break_12_50.xml.time`。其中的 macOS `/usr/bin/time -l` 数据可提供系统测得的峰值 RSS 和实际耗时。
