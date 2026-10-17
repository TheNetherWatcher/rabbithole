# Toy model of an RCU grace period. Not the kernel: it keeps only the rule
# "the wait ends when every CPU has passed a quiescent state after the unlink".
import random, statistics, sys

def sim(cpus=16, mean_read_us=50, tick_us=1000, trials=2000, seed=1):
    rnd = random.Random(seed)
    waits, uaf_if_free_now = [], 0
    for _ in range(trials):
        worst = 0.0
        for _c in range(cpus):
            # Is this CPU inside a read section at the unlink instant?
            duty = mean_read_us / (mean_read_us + 200.0)   # reader ~ mean_read_us, then 200 us of other work
            if rnd.random() < duty:
                remaining = rnd.expovariate(1.0 / mean_read_us)   # old reader still running
                uaf_if_free_now += 1
                t = remaining + 5  # QS right after the reader ends (a switch)
            else:
                t = rnd.uniform(0, tick_us)  # waits for its next scheduler event (tick/idle/switch)
            worst = max(worst, t)
        waits.append(worst)
    waits.sort()
    return statistics.mean(waits), waits[int(0.99 * len(waits))], uaf_if_free_now / trials

if __name__ == '__main__':
    print(f'{"cpus":>5} {"read_us":>8} {"GP mean us":>11} {"GP p99 us":>10} {"old readers at unlink":>22}')
    for cpus in (1, 4, 16, 64, 256):
        for rd in (10, 500):
            m, p99, n = sim(cpus=cpus, mean_read_us=rd)
            print(f'{cpus:>5} {rd:>8} {m:>11.0f} {p99:>10.0f} {n:>22.2f}')
    print('\nFree at unlink instead of waiting: any non-zero last column is a use-after-free.')
