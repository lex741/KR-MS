"""Запуск верифікації та всіх експериментів; результати - у results/."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sim import experiments as ex  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def main() -> None:
    t0 = time.time()
    ex.save_json(f"{OUT}/trace.json", ex.event_trace())
    print("trace", round(time.time() - t0, 1))

    ver = ex.verification()
    ex.save_csv(f"{OUT}/verification.csv", ver)
    print("verification", round(time.time() - t0, 1))

    ex.save_json(f"{OUT}/transient.json", ex.transient())
    print("transient", round(time.time() - t0, 1))

    ex.save_json(f"{OUT}/runs_study.json", ex.runs_study())
    ex.save_json(f"{OUT}/distribution_law.json", ex.distribution_law())
    print("runs", round(time.time() - t0, 1))

    base = ex.replicate(ex.base_config(), ex.P_RUNS, seed0=1)
    summary = ex.summarize(base)
    dist = {}
    for r in base:
        for k, v in r.lb_time_distribution.items():
            dist[k] = dist.get(k, 0.0) + v / len(base)
    ex.save_json(f"{OUT}/base.json", {"summary": summary, "lb_distribution": dist,
                                      "runs": [{k: getattr(r, k) for k in ex.OUTPUTS} for r in base]})
    print("base", round(time.time() - t0, 1))

    ex.save_csv(f"{OUT}/threshold_sweep.csv", ex.threshold_sweep())
    print("sweep", round(time.time() - t0, 1))

    ex.save_csv(f"{OUT}/threshold_sweep_stress.csv",
                ex.threshold_sweep(levels=range(10, 26), **ex.STRESS))
    print("sweep stress", round(time.time() - t0, 1))

    ex.save_json(f"{OUT}/anova.json", ex.anova())
    ex.save_json(f"{OUT}/anova_10_20.json",
                 ex.anova(levels=(10, 15, 20), responses=("share_reserve_packets",)))
    print("anova", round(time.time() - t0, 1))

    ex.save_json(f"{OUT}/factorial.json", ex.factorial())
    print("factorial", round(time.time() - t0, 1))

    ex.save_csv(f"{OUT}/proposals.csv", ex.proposals())
    stress = {}
    for name, kw in (("thr5", {"threshold_b": 5}), ("base", {})):
        s = ex.summarize(ex.replicate(ex.base_config(**kw, **ex.STRESS), ex.P_RUNS, seed0=6001))
        stress[name] = {k: s[k]["mean"] for k in ("p_overflow_b", "wb_mean",
                                                  "share_reserve_packets", "transit_mean")}
        stress[name]["lb_max"] = s["lb_max"]["max"]
    ex.save_json(f"{OUT}/proposals_stress.json", stress)
    print("proposals", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
