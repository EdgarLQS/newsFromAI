"""测试 serve 模块的基础功能"""


import pytest

from news_from_ai.serve.task_state import TaskState, TaskStateManager


def test_task_state_initial():
    """测试任务状态初始值"""
    state = TaskState()
    assert state.status == "idle"
    assert state.task_type is None
    assert state.step is None
    assert state.message is None
    assert state.error is None
    assert state.should_stop is False


def test_task_state_update():
    """测试任务状态更新"""
    state = TaskState()
    state.update(status="running", task_type="pipeline", step="collect")

    assert state.status == "running"
    assert state.task_type == "pipeline"
    assert state.step == "collect"
    assert state.updated_at is not None


def test_task_state_reset():
    """测试任务状态重置"""
    state = TaskState()
    state.update(status="running", task_type="pipeline")
    state.reset()

    assert state.status == "idle"
    assert state.task_type is None


def test_task_state_to_dict():
    """测试任务状态转字典"""
    state = TaskState()
    state.update(status="running", task_type="pipeline", step="collect")

    result = state.to_dict()
    assert result["status"] == "running"
    assert result["task_type"] == "pipeline"
    assert result["step"] == "collect"
    assert "updated_at" in result


def test_task_state_manager():
    """测试任务状态管理器"""
    manager = TaskStateManager()

    # 初始状态
    status = manager.get_status()
    assert status["status"] == "idle"

    # 更新状态
    manager.update(status="running", task_type="pipeline")
    status = manager.get_status()
    assert status["status"] == "running"
    assert status["task_type"] == "pipeline"

    # 重置
    manager.reset()
    status = manager.get_status()
    assert status["status"] == "idle"


def test_task_state_manager_write_lock():
    """测试写任务锁"""
    manager = TaskStateManager()

    # 锁应该可用
    assert manager.is_write_lock_available()

    # 获取锁
    assert manager.acquire_write_lock()

    # 锁应该不可用
    assert not manager.is_write_lock_available()

    # 非阻塞获取应该失败
    assert not manager.acquire_write_lock(blocking=False)

    # 释放锁
    assert manager.release_write_lock()

    # 锁应该再次可用，重复释放不应抛出异常
    assert manager.is_write_lock_available()
    assert not manager.release_write_lock()


def test_task_state_should_stop():
    """测试优雅关闭标志"""
    manager = TaskStateManager()

    assert not manager.get_should_stop()
    manager.set_should_stop()
    assert manager.get_should_stop()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
