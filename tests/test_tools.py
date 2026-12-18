import threading
import pytest
from musitu_infra.tools import ToolRunner

def test_isolated_tool():
    runner=ToolRunner()
    assert runner.run("sum",[1,2,3],timeout=15)=={"result":6}
    with pytest.raises(ValueError):runner.run("unregistered",[])
    with pytest.raises(TimeoutError):runner.run("delay",30,timeout=1)
    cancel=threading.Event(); timer=threading.Timer(.5,cancel.set);timer.start()
    try:
        with pytest.raises(InterruptedError):runner.run("delay",30,timeout=15,cancel=cancel)
    finally:timer.cancel()
