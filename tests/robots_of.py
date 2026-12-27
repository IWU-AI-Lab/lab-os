"""The robots of a brain in a test: a plug-in keeps each of them by its name (issue #781)."""

from lab_os.plugins.raspbot.page import CARS, Car
from lab_os.plugins.ros2.driver import Ros2Desk
from lab_os.plugins.ros2.page import ROS2


def the_car(app) -> Car:
    """The only Raspbot."""
    (car,) = app[CARS].values()
    return car


def the_ros2(app) -> Ros2Desk:
    """The only ROS 2 robot."""
    (desk,) = app[ROS2].values()
    return desk
