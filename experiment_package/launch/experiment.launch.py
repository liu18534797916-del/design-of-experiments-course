"""Запуск полного стенда HW5: Gazebo + SCOUT + локализация + Nav2.

Один процесс поднимает всё, что нужно для автоматического эксперимента:
  1. gz sim (headless по умолчанию) с полигоном arena.world;
  2. спавн SCOUT в точке START и мост scan/clock (пакет scout_gazebo);
  3. мост сервисов Gazebo create/remove/set_pose (для препятствий и телепорта);
  4. активация контроллеров ros2_control (пакет scout_control);
  5. map_server + локализация по истинной позе Gazebo + Nav2 (DWB).

Узел эксперимента запускается отдельно:
    ros2 run experiment_package run_experiment --reps 10
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, IncludeLaunchDescription,
                            SetEnvironmentVariable)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.descriptions import ParameterFile
from nav2_common.launch import ReplaceString, RewrittenYaml


def generate_launch_description():
    pkg = get_package_share_directory('experiment_package')
    pkg_gz = get_package_share_directory('ros_gz_sim')
    pkg_scout_gz = get_package_share_directory('scout_gazebo')
    pkg_scout_ctrl = get_package_share_directory('scout_control')
    pkg_desc = get_package_share_directory('scout_description')

    namespace = LaunchConfiguration('namespace')
    gui = LaunchConfiguration('gui')
    world = LaunchConfiguration('world')
    params_file = LaunchConfiguration('params_file')
    x = LaunchConfiguration('x')
    y = LaunchConfiguration('y')
    z_rot = LaunchConfiguration('z_rot')

    declare = [
        DeclareLaunchArgument('namespace', default_value='scout'),
        DeclareLaunchArgument('gui', default_value='false',
                              description='Поднять клиент Gazebo (для записи видео)'),
        DeclareLaunchArgument('world',
                              default_value=os.path.join(pkg, 'worlds', 'arena.world')),
        DeclareLaunchArgument('params_file',
                              default_value=os.path.join(pkg, 'config', 'nav2_params.yaml')),
        DeclareLaunchArgument('x', default_value='1.0'),
        DeclareLaunchArgument('y', default_value='1.2'),
        DeclareLaunchArgument('z_rot', default_value='0.0'),
    ]

    # --- 1. Gazebo ---------------------------------------------------------
    gz_args_headless = ['-r -s -v2 --headless-rendering ', world]
    gz_args_gui = ['-g -v2']

    gz_server = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(pkg_gz, 'launch', 'gz_sim.launch.py')),
        launch_arguments={'gz_args': gz_args_headless,
                          'on_exit_shutdown': 'true'}.items())

    gz_client = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(pkg_gz, 'launch', 'gz_sim.launch.py')),
        launch_arguments={'gz_args': gz_args_gui}.items(),
        condition=IfCondition(gui))

    # --- 2. Робот + мост топиков ------------------------------------------
    spawn = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_scout_gz, 'launch', 'spawn.launch.py')),
        launch_arguments={'namespace': namespace, 'robot_name': namespace,
                          'x': x, 'y': y, 'z_rot': z_rot}.items())

    # --- 3. Мост сервисов Gazebo и истинной позы робота ---------------------
    # dynamic_pose/info содержит позу модели scout в кадре world; кадр world
    # совпадает с map, поэтому поза годится как ground truth для локализации.
    gz_services_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        name='gz_entity_bridge',
        output='screen',
        arguments=[
            '/world/arena/create@ros_gz_interfaces/srv/SpawnEntity',
            '/world/arena/remove@ros_gz_interfaces/srv/DeleteEntity',
            '/world/arena/set_pose@ros_gz_interfaces/srv/SetEntityPose',
            '/world/arena/dynamic_pose/info@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V',
        ],
        remappings=[('/world/arena/dynamic_pose/info',
                     ['/', namespace, '/gt_pose'])],
    )

    # --- 4. Контроллеры ros2_control --------------------------------------
    control = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_scout_ctrl, 'launch', 'control.launch.py')),
        launch_arguments={'namespace': namespace}.items())

    # --- 5. Локализация + Nav2 --------------------------------------------
    remapped = ReplaceString(
        source_file=params_file,
        replacements={'<robot_namespace>': ('/', namespace)})
    configured_params = ParameterFile(
        RewrittenYaml(source_file=remapped, root_key=namespace, param_rewrites={},
                      convert_types=True),
        allow_substs=True)

    remappings = [('/tf', 'tf'), ('/tf_static', 'tf_static')]
    cmd_remappings = remappings + [('cmd_vel', 'diff_drive_controller/cmd_vel')]

    map_server = Node(package='nav2_map_server', executable='map_server',
                      name='map_server', output='screen', namespace=namespace,
                      parameters=[configured_params], remappings=remappings)
    localizer = Node(package='experiment_package', executable='gt_localizer',
                     name='gt_localizer', output='screen', namespace=namespace,
                     parameters=[configured_params], remappings=remappings)
    lifecycle_loc = Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
                         name='lifecycle_manager_localization', output='screen',
                         namespace=namespace, parameters=[configured_params])

    bt_navigator = Node(package='nav2_bt_navigator', executable='bt_navigator',
                        name='bt_navigator', output='screen', namespace=namespace,
                        parameters=[configured_params], remappings=remappings)
    planner = Node(package='nav2_planner', executable='planner_server',
                   name='planner_server', output='screen', namespace=namespace,
                   parameters=[configured_params], remappings=remappings)
    controller = Node(package='nav2_controller', executable='controller_server',
                      name='controller_server', output='screen', namespace=namespace,
                      parameters=[configured_params], remappings=cmd_remappings)
    behavior = Node(package='nav2_behaviors', executable='behavior_server',
                    name='behavior_server', output='screen', namespace=namespace,
                    parameters=[configured_params], remappings=cmd_remappings)
    smoother = Node(package='nav2_smoother', executable='smoother_server',
                    name='smoother_server', output='screen', namespace=namespace,
                    parameters=[configured_params], remappings=remappings)
    lifecycle_nav = Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
                         name='lifecycle_manager_navigation', output='screen',
                         namespace=namespace, parameters=[configured_params])

    ld = LaunchDescription()
    ld.add_action(SetEnvironmentVariable('GZ_SIM_RESOURCE_PATH', pkg_desc))
    for action in declare:
        ld.add_action(action)
    ld.add_action(gz_server)
    ld.add_action(gz_client)
    ld.add_action(spawn)
    ld.add_action(gz_services_bridge)
    ld.add_action(control)
    ld.add_action(map_server)
    ld.add_action(localizer)
    ld.add_action(lifecycle_loc)
    ld.add_action(bt_navigator)
    ld.add_action(planner)
    ld.add_action(controller)
    ld.add_action(behavior)
    ld.add_action(smoother)
    ld.add_action(lifecycle_nav)
    return ld
