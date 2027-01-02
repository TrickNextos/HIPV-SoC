# Extra FIFO tests: every cycle is compared against a Python model.
import random
from collections import deque

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

DEPTH = 16          # must match the DEPTH parameter of the build
WIDTH = 8


async def reset(dut):
    dut.Push.value = 0
    dut.Pop.value = 0
    dut.Din.value = 0
    dut.reset.value = 1
    for _ in range(2):
        await FallingEdge(dut.clk)
    dut.reset.value = 0


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset(dut)
    model = deque()
    await check(dut, model)
    return model


async def check(dut, model):
    await Timer(1, unit="ns")
    n = len(model)
    assert int(dut.Level.value) == n, f"Level={int(dut.Level.value)}, expected {n}"
    assert int(dut.Empty.value) == (n == 0), f"Empty wrong at level {n}"
    assert int(dut.Full.value) == (n == DEPTH), f"Full wrong at level {n}"
    if n:
        got = int(dut.Dout.value)
        assert got == model[0], f"Dout={got:#x}, expected {model[0]:#x}"


async def step(dut, model, push=0, pop=0, din=0):
    """One clock cycle; decisions use the state before the edge."""
    do_push = push and len(model) < DEPTH
    do_pop = pop and len(model) > 0
    dut.Push.value = push
    dut.Pop.value = pop
    dut.Din.value = din
    await FallingEdge(dut.clk)
    if do_pop:
        model.popleft()
    if do_push:
        model.append(din)
    await check(dut, model)


@cocotb.test()
async def test_fill_overflow_drain(dut):
    m = await start(dut)
    for i in range(DEPTH + 3):
        await step(dut, m, push=1, din=i + 1)
    for _ in range(DEPTH + 3):
        await step(dut, m, pop=1)


@cocotb.test()
async def test_push_pop_when_empty(dut):
    m = await start(dut)
    await step(dut, m, push=1, pop=1, din=0x5A)
    await step(dut, m, pop=1)


@cocotb.test()
async def test_push_pop_when_full(dut):
    m = await start(dut)
    for i in range(DEPTH):
        await step(dut, m, push=1, din=i)
    await step(dut, m, push=1, pop=1, din=0xEE)     # push ignored
    while m:
        await step(dut, m, pop=1)


@cocotb.test()
async def test_streaming_wraps_pointers(dut):
    """Constant level while both pointers go round several times."""
    m = await start(dut)
    for level in (1, DEPTH // 2, DEPTH - 1):
        while len(m) < level:
            await step(dut, m, push=1, din=len(m))
        for i in range(3 * DEPTH):
            await step(dut, m, push=1, pop=1, din=(i * 7) & 0xFF)


@cocotb.test()
async def test_reset_with_data(dut):
    m = await start(dut)
    for i in range(5):
        await step(dut, m, push=1, din=i)
    await reset(dut)
    m.clear()
    await check(dut, m)
    await step(dut, m, push=1, din=0xA5)


@cocotb.test()
async def test_random_biased(dut):
    """Phases that favour filling or draining, so both ends are hit."""
    rng = random.Random(1)
    m = await start(dut)
    for phase in range(40):
        p_push, p_pop = (0.9, 0.2) if phase % 2 == 0 else (0.2, 0.9)
        for _ in range(100):
            await step(dut, m, push=int(rng.random() < p_push),
                       pop=int(rng.random() < p_pop),
                       din=rng.getrandbits(WIDTH))
