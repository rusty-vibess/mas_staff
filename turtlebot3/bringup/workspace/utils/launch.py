"""Shared robot launch and process supervision."""

from pathlib import Path

from launch import LaunchDescription
from launch.actions import ExecuteProcess, OpaqueFunction, RegisterEventHandler, Shutdown, TimerAction
from launch.event_handlers import OnProcessExit, OnProcessIO


def stop_session(event, context):
    if context.is_shutdown:
        return []

    if event.returncode != 0:
        raise RuntimeError(f"{event.process_name} exited with status {event.returncode}")

    return [Shutdown(reason=f"{event.process_name} closed")]


def _start_bringup(context, launch_robot):
    if context.environment.get("RMW_IMPLEMENTATION") != "rmw_zenoh_cpp":
        return launch_robot(context)

    launcher = Path(__file__).resolve().parents[3] / "utils/RMW_zenoh/scripts/zenoh_router.sh"
    router = ExecuteProcess(
        cmd=["bash", str(launcher)],
        name="rmw_zenohd",
        output="screen",
    )
    waiting = True
    marker = b"Started Zenoh router with id "
    tail = b""

    def fail_if_waiting(context):
        nonlocal waiting
        if waiting and not context.is_shutdown:
            waiting = False
            raise RuntimeError("Zenoh router did not report readiness within 15 seconds")

    deadline = TimerAction(period=15.0, actions=[OpaqueFunction(function=fail_if_waiting)])

    def on_stdout(event):
        nonlocal waiting, tail
        if not waiting or context.is_shutdown:
            return

        # launch can split the readiness message across stdout events
        output = tail + event.text
        if marker not in output:
            tail = output[-(len(marker) - 1):]

            return

        waiting = False
        deadline.cancel()

        return launch_robot(context)

    return [
        RegisterEventHandler(OnProcessIO(target_action=router, on_stdout=on_stdout)),
        deadline,
        router,
    ]


def robot_launch_description(launch_robot):
    return LaunchDescription([
        RegisterEventHandler(OnProcessExit(on_exit=stop_session)),
        OpaqueFunction(function=_start_bringup, args=[launch_robot]),
    ])
