#!/usr/bin/env bash
# Поднять стенд с графикой для записи видео.
#
# Перед запуском серия и старый headless-стенд должны быть остановлены:
# второй gz sim на том же мире не поднимется. Скрипт ничего не убивает —
# только запускает Gazebo с клиентом и RViz с правильными подписками.
#
#     bash docs/gui_demo.sh
#     python3 docs/record_video.py find     # проверить, что окна видны
#     python3 docs/record_video.py shot     # кадр-постер
#     python3 docs/record_video.py run 30   # видео
cd /home/shuai/桌面/hw5_ws || exit 1

# setup.bash обращается к незаданным переменным, поэтому -u включаем после.
# scout_gazebo/scout_control лежат в отдельном оверлее /data/nav_ws.
source /opt/ros/jazzy/setup.bash
source /data/nav_ws/install/setup.bash
source install/setup.bash
set -u

# Клиент Gazebo (-g) подключается к уже поднятому серверу и рисует сцену
# сам; сервер остаётся с --headless-rendering, камеры в опытах не нужны.
nohup ros2 launch experiment_package experiment.launch.py gui:=true \
    > /tmp/hw5_gui.log 2>&1 &
echo "стенд запущен: pid $!"
sleep 20

# /tf и /tf_static в RViz глобальные, а стенд живёт в /scout.
nohup rviz2 -d docs/hw5_view.rviz --ros-args \
    -r /tf:=/scout/tf -r /tf_static:=/scout/tf_static \
    > /tmp/hw5_rviz.log 2>&1 &
echo "rviz запущен: pid $!"
sleep 8

python3 docs/record_video.py find
