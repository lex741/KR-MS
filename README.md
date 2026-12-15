# Імітаційна модель системи передачі даних A → B → C (завдання B3)

Курсова робота з освітнього компоненту «Моделювання систем. Курсова робота».
Формалізм – мережа масового обслуговування. Мова – Python 3.

## Структура

- `sim/distributions.py` – генератори часових затримок (d, unif(d, s), exp(d))
- `sim/statistics.py` – збір статистики з урахуванням нерівних інтервалів між подіями
- `sim/elements.py` – універсальні елементи мережі масового обслуговування: Create (генератор), Process (СМО), Channel, Route/Router (маршрути), QueueGroup (обмеження на суму довжин черг), StateDependentDelay (затримка з логічною умовою), Request
- `sim/model.py` – універсальний алгоритм імітації мережі МО (просування часу до найближчої події, уніфікована зміна стану)
- `sim/network.py` – конструювання мережі системи B3 з універсальних елементів, Config, Results
- `sim/experiments.py` – верифікація, перехідний період, кількість прогонів, закон розподілу черги (χ²), перебір порогу, ANOVA, факторний експеримент, пропозиції
- `run_all.py` – запуск усіх експериментів, результати в `results/`
- `plots.py`, `schemes.py`, `diagrams/*.dot` – рисунки в `figures/`

## Запуск

```
pip install numpy scipy matplotlib
python run_all.py      # ~4 хв, створює results/*.csv, results/*.json
python plots.py        # графіки
python schemes.py      # схема мережі масового обслуговування
dot -Tpng -Gdpi=200 diagrams/bpmn.dot -o figures/bpmn.png
dot -Tpng -Gdpi=200 diagrams/uml.dot -o figures/uml.png
```

Один прогін з базовими параметрами:

```python
from sim.network import Config, simulate
r = simulate(Config(t_mod=105_000, warmup=5_000, seed=1))
print(r.share_reserve_packets, r.lb_mean, r.wb_mean, r.p_overflow_b)
```

Одиниця модельного часу – 1 мс.
