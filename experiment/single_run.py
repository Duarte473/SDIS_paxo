"""
Run ONE single-decree Paxos instance and print one JSON line with the results.

Usage:
  python experiment/single_run.py --acceptors 3 --proposers 1 --seed 1 \
      [--learners 1] [--delay-ms 10] [--jitter-ms 2] [--offset-ms 0] \
      [--trace trace.txt]

Timing is REAL wall-clock time (time.time()) on one machine: every agent is a
separate OS process, and every protocol message waits delay + U(0, jitter)
in the mailbox before it is delivered.
"""
import argparse
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "third_party", "python-paxos"))

import multiprocessing as mp  # noqa: E402

from paxos import SystemConfig  # noqa: E402
from paxos.messages import ClientRequestMsg  # noqa: E402
from paxos.sim import System  # noqa: E402

from instrumented import DelayedLoggingMailbox, TimedLearner  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--acceptors", type=int, required=True)
    ap.add_argument("--proposers", type=int, required=True)
    ap.add_argument("--learners", type=int, default=1)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--delay-ms", type=float, default=10.0)
    ap.add_argument("--jitter-ms", type=float, default=2.0)
    ap.add_argument("--offset-ms", type=float, default=30.0,
                    help="second proposer's request starts at U(0, offset)")
    ap.add_argument("--timeline", default=None,
                    help="write a readable message timeline to this file")
    ap.add_argument("--trace", default=None,
                    help="file for the simulator's own printed trace")
    args = ap.parse_args()

    out = os.fdopen(os.dup(1), "w")  # real stdout, for the JSON result
    if args.trace:  # send the simulator's verbose prints to a file
        f = open(args.trace, "w")
        os.dup2(f.fileno(), 1)
        sys.stdout = os.fdopen(1, "w", buffering=1)
    else:
        sys.stdout = open(os.devnull, "w")

    rng = random.Random(args.seed)
    DelayedLoggingMailbox.delay_s = args.delay_ms / 1000
    DelayedLoggingMailbox.jitter_s = args.jitter_ms / 1000
    DelayedLoggingMailbox.seed = args.seed

    config = SystemConfig(args.proposers, args.acceptors, args.learners,
                          learner_class=TimedLearner,
                          message_timeout=0.2)
    system = System(config, mailbox=DelayedLoggingMailbox)
    system.start()
    time.sleep(0.3)  # let every process receive its configuration

    # Client requests: proposer i proposes value "v<i>".
    requests = []
    t0 = time.time()
    offsets = [0.0] + [rng.uniform(0, args.offset_ms / 1000)
                       for _ in range(args.proposers - 1)]
    for pid, off in sorted(zip(config.proposer_ids, offsets), key=lambda x: x[1]):
        wait = t0 + off - time.time()
        if wait > 0:
            time.sleep(wait)
        system.mailbox.send(pid, ClientRequestMsg(None, "v{}".format(pid)))
        requests.append({"proposer": pid, "t": time.time() - t0,
                         "value": "v{}".format(pid)})

    system.shutdown_agents()   # returns once the network has been idle
    system.logger.print_results()
    system.quit()

    # Drain the event log.
    events = []
    while True:
        try:
            events.append(system.mailbox.events.get(timeout=0.2))
        except Exception:
            break
    events.sort(key=lambda e: e[1])

    if args.timeline:
        role = {}
        for i in config.proposer_ids: role[i] = "P{}".format(i)
        for k, i in enumerate(config.acceptor_ids): role[i] = "A{}".format(k + 1)
        for k, i in enumerate(config.learner_ids): role[i] = "L{}".format(k + 1)
        lines = []
        for r in requests:
            lines.append((r["t"] * 1000, "cliente -> P{}  peticion {}".format(
                r["proposer"], r["value"])))
        for e in events:
            t = (e[1] - t0) * 1000
            if e[0] in ("send", "deliver"):
                lines.append((t, "{:<8}  {:>3} -> {:<3} {:<9} n={} valor={}".format(
                    "ENVIA" if e[0] == "send" else "ENTREGA",
                    role[e[2]], role[e[3]], e[4], e[5], e[6])))
            else:
                lines.append((t, "APRENDE   {} el valor {} (propuesta n={})".format(
                    role[e[2]], e[6], e[5])))
        with open(args.timeline, "w") as tf:
            tf.write("# {} aceptadores, {} proponentes, semilla {}\n".format(
                args.acceptors, args.proposers, args.seed))
            for t, line in sorted(lines, key=lambda x: x[0]):
                tf.write("{:7.1f} ms  {}\n".format(t, line))

    sent = [e for e in events if e[0] == "send"]
    delivered = [e for e in events if e[0] == "deliver"]
    learns = [e for e in events if e[0] == "learn"]

    # Correctness: a value is CHOSEN when a majority of acceptors accepted the
    # same proposal number. Collect the distinct chosen values.
    majority = args.acceptors // 2 + 1
    accepted_by = {}
    for e in sent:
        if e[4] == "accepted" and e[2] in config.acceptor_ids:
            accepted_by.setdefault((e[5], e[6]), set()).add(e[2])
    chosen = sorted({v for (n, v), s in accepted_by.items() if len(s) >= majority})
    learned = sorted({e[6] for e in learns})

    by_type = {}
    for e in sent:
        by_type[e[4]] = by_type.get(e[4], 0) + 1

    first_req = t0
    first_learn = learns[0][1] if learns else None
    winner = learns[0][6] if learns else None
    proposers_started_phase2 = sorted({e[2] for e in sent if e[4] == "accept"})

    result = {
        "acceptors": args.acceptors,
        "proposers": args.proposers,
        "learners": args.learners,
        "seed": args.seed,
        "delay_ms": args.delay_ms,
        "jitter_ms": args.jitter_ms,
        "decided": first_learn is not None,
        "decision_time_ms": None if first_learn is None
        else round((first_learn - first_req) * 1000, 2),
        "msgs_sent": len(sent),
        "msgs_delivered": len(delivered),
        "msgs_by_type": by_type,
        "chosen_values": chosen,
        "learned_values": learned,
        "safety_ok": len(chosen) <= 1 and len(learned) <= 1 and
        (not chosen or learned == chosen),
        "winner_value": winner,
        "proposers_reaching_phase2": proposers_started_phase2,
        "requests": requests,
    }
    out.write(json.dumps(result) + "\n")
    out.flush()


if __name__ == "__main__":
    if hasattr(mp, "get_all_start_methods") and "fork" in mp.get_all_start_methods():
        mp.set_start_method("fork")
    main()
