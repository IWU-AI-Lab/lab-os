"""Issue #675: the lab's words as they sound. The pages keep the text as it is."""

import pytest

from lab_os.hub.voice import plain_words, speakable


@pytest.mark.parametrize(
    ("written", "spoken"),
    [
        ("Raspbot, raspbot2 and Raspbots", "Rasp-bot, Rasp-bot two and Rasp-bots"),
        ("so101-white and the SO-101.", "S O one-oh-one white and the S O one-oh-one."),
        ("so101-green-cam-wrist", "S O one-oh-one green cam wrist"),
        ("xarm1 is an xArm 1S", "X-arm one is an X-arm one S"),
        ("ROS 2 and ros2", "Ross two and Ross two"),
        ("The URDF, the IMU", "The U R D F, the I M U"),
        ("Teleop and teleop", "Tele-op and tele-op"),
        ("STOP is not confirmed.", "Stop is not confirmed."),
        ("I am J.A.R.V.I.S. Hello.", "I am Jarvis. Hello."),
        ("42° in 1.5 s", "42 degrees in 1.5 seconds"),
        ("1 s, 0.3s, 20cm, 1 cm", "1 second, 0.3 seconds, 20 centimetres, 1 centimetre"),
        ("30°/s and 0.5 m/s", "30 degrees per second and 0.5 metres per second"),
        ("wrist_roll", "wrist roll"),
        ("LeRobot in LeLab, hey Jarvis", "LeRobot in LeLab, hey Jarvis"),
        ("the 90s, 3D, 52 °C, 192.168.8.130", "the 90s, 3D, 52 °C, 192.168.8.130"),
    ],
)  # fmt: skip
def test_the_words_as_they_sound(written, spoken):
    assert speakable(written) == spoken


def test_the_pages_keep_the_words():
    assert plain_words("**xarm1** moved 20 cm.") == "xarm1 moved 20 cm."
