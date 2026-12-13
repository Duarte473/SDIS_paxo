"""
Instrumentation around gdub/python-paxos (third_party/python-paxos).

Nothing in the protocol logic (prepare/promise/accept/accepted) is changed.
We only:
  * subclass the simulator's Mailbox to (a) deliver every message after a fixed
    network delay plus a small seeded jitter, and (b) log every protocol message
    when it is SENT and when it is DELIVERED;
  * subclass Learner to log, with a timestamp, the moment it learns a value.

All events go to a multiprocessing Queue that the single-run script drains.
"""
import heapq
import itertools
import queue
import random
import time
from multiprocessing import Queue

from paxos import Learner
from paxos.messages import (PrepareMsg, PrepareResponseMsg, AcceptMsg,
                            AcceptResponseMsg)
from paxos.sim import Mailbox

PROTOCOL_TYPES = {
    PrepareMsg: "prepare",            # phase 1a
    PrepareResponseMsg: "promise",    # phase 1b
    AcceptMsg: "accept",              # phase 2a
    AcceptResponseMsg: "accepted",    # phase 2b (to proposer + learners)
}


def msg_type(msg):
    return PROTOCOL_TYPES.get(type(msg))


def describe(msg):
    """(proposal number, value) carried by a protocol message.

    For a promise (phase 1b) the interesting value is the highest proposal the
    acceptor had ALREADY accepted, which forces the proposer's choice; it is
    reported as 'previo:<n>/<value>' (None if the acceptor accepted nothing).
    """
    p = msg.proposal
    if isinstance(msg, PrepareResponseMsg):
        h = msg.highest_proposal
        prev = None if h.number < 0 else "previo:{}/{}".format(h.number, h.value)
        return p.number, prev
    return p.number, p.value


class DelayedLoggingMailbox(Mailbox):
    """
    Mailbox with a fixed per-message network delay (+ seeded uniform jitter)
    and an event log of protocol messages.

    Every message still goes through the original single funnel queue, so FIFO
    order and reliable delivery from the original simulator are preserved
    except that jitter may reorder messages, as in a real network.
    """

    # Set by the run script before System() is created.
    delay_s = 0.010
    jitter_s = 0.002
    seed = 0

    def __init__(self, config):
        super().__init__(config)
        self.events = Queue()
        self.rng = random.Random(self.seed)

    # Called inside the agent processes.
    def send(self, to, msg):
        self.message_count += 1
        t = time.time()
        kind = msg_type(msg)
        if kind is not None:
            number, value = describe(msg)
            self.events.put(("send", t, msg.source, to, kind, number, value))
        self.funnel.put((to, msg, t))

    # Runs as a thread in the main process: delivers messages when due.
    def run(self):
        pending = []          # heap of (deliver_at, seq, dest, msg)
        seq = itertools.count()
        while True:
            if not self.active and self.terminate:
                break
            now = time.time()
            if (self.active and self.last_seen and not pending and
                    now - self.last_seen > self.timeout_interval):
                self.active = False
            # Deliver everything that is due.
            while pending and pending[0][0] <= now:
                _, _, dest, msg = heapq.heappop(pending)
                kind = msg_type(msg)
                if kind is not None:
                    number, value = describe(msg)
                    self.events.put(("deliver", time.time(), msg.source, dest,
                                     kind, number, value))
                self.inbox[dest].put(msg)
                self.last_seen = time.time()
            wait = 0.05
            if pending:
                wait = max(0.0, min(wait, pending[0][0] - time.time()))
            try:
                dest, msg, t_sent = self.funnel.get(timeout=wait or 0.0005)
            except queue.Empty:
                continue
            self.last_seen = time.time()
            if msg_type(msg) is None:
                deliver_at = t_sent          # control messages: no delay
            else:
                deliver_at = t_sent + self.delay_s + self.rng.uniform(0, self.jitter_s)
            heapq.heappush(pending, (deliver_at, next(seq), dest, msg))


class TimedLearner(Learner):
    """Learner that also reports when it learns a value."""

    def log_result(self, msg):
        super().log_result(msg)
        self.mailbox.events.put(("learn", time.time(), self.pid, None, None,
                                 msg.proposal.number, msg.proposal.value))
