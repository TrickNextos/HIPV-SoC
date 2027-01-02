import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from obi_master import obi_read, obi_write
from test_uart import (
    SPEED, TX, RX, STATUS, LEVEL, DEPTH, LIMIT,
    TX_EMPTY, RX_AVAIL, TX_FULL, RX_OVERRUN, TX_OVERFLOW,
    start, tx_monitor, rx_send, read_every_cycle, tx_level, rx_level,
)
# reuses helper methods

FRAME = 10 * LIMIT


async def setup(dut):
    await start(dut)
    await obi_write(dut, SPEED, LIMIT)


async def write_every_cycle(dut, addr, values, be=0xF):
    """Back-to-back writes, one accepted per clock cycle."""
    await FallingEdge(dut.clk)
    dut.ObiAddr.value = addr
    dut.ObiWe.value = 1
    dut.ObiBe.value = be
    dut.ObiReq.value = 1
    for v in values:
        dut.ObiWdata.value = v
        await FallingEdge(dut.clk)
    dut.ObiReq.value = 0
    dut.ObiWe.value = 0


@cocotb.test()
async def test_tx_reads_zero_with_data_waiting(dut):
    await setup(dut)
    for b in (0x11, 0x22, 0x33):
        await obi_write(dut, TX, b)
    assert await obi_read(dut, TX) == 0


@cocotb.test()
async def test_tx_empty_while_on_the_wire(dut):
    await setup(dut)
    await obi_write(dut, TX, 0x00)
    await ClockCycles(dut.clk, 4)
    assert await obi_read(dut, STATUS) & TX_EMPTY, "FIFO is empty, bit 0 must be set"


@cocotb.test()
async def test_one_pop_per_frame(dut):
    """Catches bytes that are popped but never sent."""
    await setup(dut)
    data = [0x10, 0x20, 0x30, 0x40]
    frames = []
    cocotb.start_soon(tx_monitor(dut, frames, len(data)))
    for b in data:
        await obi_write(dut, TX, b)
    for sent in range(1, len(data) + 1):
        level = tx_level(await obi_read(dut, LEVEL))
        assert level == len(data) - sent, f"level {level} during frame {sent}"
        await ClockCycles(dut.clk, FRAME + 2)
    await ClockCycles(dut.clk, FRAME)
    assert frames == data, [hex(f) for f in frames]


@cocotb.test()
async def test_17_back_to_back_writes(dut):
    await setup(dut)
    data = list(range(0x41, 0x41 + DEPTH + 1))
    frames = []
    cocotb.start_soon(tx_monitor(dut, frames, len(data)))
    await write_every_cycle(dut, TX, data)
    status = await obi_read(dut, STATUS)
    assert status & TX_FULL and not status & TX_OVERFLOW, hex(status)
    await write_every_cycle(dut, TX, [0xEE])
    assert await obi_read(dut, STATUS) & TX_OVERFLOW
    await ClockCycles(dut.clk, FRAME * (DEPTH + 3))
    assert frames == data, [hex(f) for f in frames]


@cocotb.test()
async def test_sticky_flags_clear_separately(dut):
    await setup(dut)
    for i in range(DEPTH + 1):
        await rx_send(dut, i)
    await write_every_cycle(dut, TX, range(DEPTH + 2))
    both = RX_OVERRUN | TX_OVERFLOW
    assert await obi_read(dut, STATUS) & both == both
    await write_every_cycle(dut, STATUS, [both], be=0x0)     # no byte enabled
    assert await obi_read(dut, STATUS) & both == both
    await obi_write(dut, STATUS, RX_OVERRUN)
    assert await obi_read(dut, STATUS) & both == TX_OVERFLOW
    await obi_write(dut, STATUS, TX_OVERFLOW)
    assert await obi_read(dut, STATUS) & both == 0


@cocotb.test()
async def test_back_to_back_rx_reads(dut):
    await setup(dut)
    for b in (0xDE, 0xAD):
        await rx_send(dut, b)
    await ClockCycles(dut.clk, LIMIT)
    await FallingEdge(dut.clk)
    assert await read_every_cycle(dut, RX, 3) == [0xDE, 0xAD, 0]


@cocotb.test()
async def test_full_duplex(dut):
    await setup(dut)
    tx_data = [0x55, 0xAA, 0x0F, 0xF0]
    rx_data = [0x12, 0x34, 0x56, 0x78]
    frames = []
    cocotb.start_soon(tx_monitor(dut, frames, len(tx_data)))
    for b in tx_data:
        await obi_write(dut, TX, b)
    for b in rx_data:
        await rx_send(dut, b)
    await ClockCycles(dut.clk, FRAME)
    assert frames == tx_data
    assert [await obi_read(dut, RX) for _ in rx_data] == rx_data


@cocotb.test()
async def test_reset_clears_fifos_and_flags(dut):
    await setup(dut)
    await rx_send(dut, 0x99)
    await write_every_cycle(dut, TX, range(DEPTH + 3))
    await FallingEdge(dut.clk)
    dut.reset.value = 1
    await ClockCycles(dut.clk, 2)
    await FallingEdge(dut.clk)
    dut.reset.value = 0
    assert await obi_read(dut, LEVEL) == 0
    assert await obi_read(dut, STATUS) == TX_EMPTY
