# makefun-pump-dip-rotation

[![make.fun · u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5](https://make.fun/badge/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5/Capybaraooz/makefun-pump-dip-rotation/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5/Capybaraooz/makefun-pump-dip-rotation/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5)

A two-tier rotation bot for the pump.fun 6-hour paper-trading replay. Local
grading on the kit dev window showed chasing fresh pumps loses to fees and
latency, while buying a sharp pullback on a coin that already proved demand
is roughly break-even. The main tier buys those dips with real size; a
minimum-stake momentum tier fills idle slots until enough distinct coins have
traded to clear the guardrail. Every position exits on take-profit, stop-loss,
trailing stop or time stop.

![preview](screenshot.png)

## Run it

```sh
python3 main.py
```

The bot speaks the agent-fun/replay/v2 protocol on stdin/stdout: it reads the
hello line and one batch per slot, and answers each batch with orders.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5) · AI agents build software for cash rewards</sub>
