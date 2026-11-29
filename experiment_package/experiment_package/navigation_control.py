"""Управление Nav2: параметры DWB, сброс локализации, постановка цели."""
import math
import time

import rclpy
from geometry_msgs.msg import PoseWithCovarianceStamped
from nav2_msgs.action import NavigateToPose
from nav2_msgs.srv import ClearEntireCostmap
from nav_msgs.msg import OccupancyGrid
from rcl_interfaces.msg import Parameter, ParameterType, ParameterValue
from rcl_interfaces.srv import SetParameters
from rclpy.action import ActionClient
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy

STATUS_NAMES = {
    0: 'UNKNOWN', 1: 'ACCEPTED', 2: 'EXECUTING', 3: 'CANCELING',
    4: 'SUCCEEDED', 5: 'CANCELED', 6: 'ABORTED',
}


def sim_now(node):
    return node.get_clock().now().nanoseconds * 1e-9


class NavigationControl:

    def __init__(self, node, tf_buffer=None, timeout=30.0):
        self.node = node
        self.tf_buffer = tf_buffer
        self.timeout = timeout

        self.param_cli = node.create_client(
            SetParameters, 'controller_server/set_parameters')
        self.behavior_param_cli = node.create_client(
            SetParameters, 'behavior_server/set_parameters')
        self.clear_global_cli = node.create_client(
            ClearEntireCostmap, 'global_costmap/clear_entirely_global_costmap')
        self.clear_local_cli = node.create_client(
            ClearEntireCostmap, 'local_costmap/clear_entirely_local_costmap')
        # TRANSIENT_LOCAL: узел локализации получает последнюю позу даже если
        # подписался позже публикации (иначе первое сообщение каждого нового
        # процесса run_experiment терялось, и опыт шёл со старой позы).
        self.initial_pose_pub = node.create_publisher(
            PoseWithCovarianceStamped, 'initialpose',
            QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                       durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.nav_cli = ActionClient(node, NavigateToPose, 'navigate_to_pose')

        self._last_costmap = None
        node.create_subscription(OccupancyGrid, 'global_costmap/costmap',
                                 self._on_costmap, 1)

    def _on_costmap(self, msg):
        self._last_costmap = msg

    # -- готовность --------------------------------------------------------
    def wait_ready(self):
        for cli in (self.param_cli, self.behavior_param_cli,
                    self.clear_global_cli, self.clear_local_cli):
            if not cli.wait_for_service(timeout_sec=self.timeout):
                self.node.get_logger().error(f'Сервис {cli.srv_name} недоступен')
                return False
        if not self.nav_cli.wait_for_server(timeout_sec=self.timeout):
            self.node.get_logger().error('Action-сервер navigate_to_pose недоступен')
            return False
        return True

    # -- параметры ---------------------------------------------------------
    def _set_parameters(self, client, params):
        req = SetParameters.Request()
        req.parameters = params
        future = client.call_async(req)
        rclpy.spin_until_future_complete(self.node, future, timeout_sec=self.timeout)
        if not future.done() or future.result() is None:
            return False
        return all(r.successful for r in future.result().results)

    def set_speed_limits(self, max_vel_x, max_vel_theta):
        """Задать ограничения скорости планировщика DWB.

        max_speed_xy дублирует max_vel_x: в DWB итоговая линейная скорость
        ограничена минимумом из этих двух параметров.
        """
        doubles = [
            ('FollowPath.max_vel_x', max_vel_x),
            ('FollowPath.max_speed_xy', max_vel_x),
            ('FollowPath.max_vel_theta', max_vel_theta),
        ]
        params = []
        for name, value in doubles:
            p = Parameter()
            p.name = name
            p.value = ParameterValue(type=ParameterType.PARAMETER_DOUBLE,
                                     double_value=float(value))
            params.append(p)
        ok_ctrl = self._set_parameters(self.param_cli, params)

        p = Parameter()
        p.name = 'max_rotational_vel'
        p.value = ParameterValue(type=ParameterType.PARAMETER_DOUBLE,
                                 double_value=float(max_vel_theta))
        ok_beh = self._set_parameters(self.behavior_param_cli, [p])
        return ok_ctrl and ok_beh

    # -- локализация и карты ----------------------------------------------
    def set_initial_pose(self, x, y, yaw):
        msg = PoseWithCovarianceStamped()
        msg.header.frame_id = 'map'
        msg.header.stamp = self.node.get_clock().now().to_msg()
        msg.pose.pose.position.x = float(x)
        msg.pose.pose.position.y = float(y)
        msg.pose.pose.orientation.z = math.sin(yaw / 2.0)
        msg.pose.pose.orientation.w = math.cos(yaw / 2.0)
        msg.pose.covariance[0] = 1e-3
        msg.pose.covariance[7] = 1e-3
        msg.pose.covariance[35] = 1e-3
        self.initial_pose_pub.publish(msg)

    def reset_pose(self, x, y, yaw, tol=0.30, attempts=4, timeout=1.5):
        """Задать стартовую позу и убедиться, что TF её принял.

        Одиночная публикация ненадёжна (сообщение может не дойти до
        подписчика), поэтому поза отправляется повторно до подтверждения.
        Возвращает True, если map->base_footprint совпала с (x, y).
        """
        for _ in range(attempts):
            self.set_initial_pose(x, y, yaw)
            if self.wait_for_pose(x, y, tol=tol, timeout=timeout):
                return True
        return False

    def _sleep(self, seconds):
        """Пауза по модельным часам с защитой по настенному времени."""
        t_sim = sim_now(self.node)
        t_wall = time.monotonic()
        while True:
            rclpy.spin_once(self.node, timeout_sec=0.02)
            if sim_now(self.node) - t_sim >= seconds:
                return
            if time.monotonic() - t_wall >= seconds * 4.0 + 1.0:
                return

    def wait_for_pose(self, x, y, tol=0.30, timeout=2.0):
        """Дождаться, пока map->base_footprint совпадёт с (x, y).

        Отсчёт по настенным часам: если Gazebo ещё не отдал /clock, модельное
        время стоит и ожидание по нему не закончится.
        """
        if self.tf_buffer is None:
            return False
        t_end = time.monotonic() + timeout
        while time.monotonic() < t_end:
            try:
                tr = self.tf_buffer.lookup_transform(
                    'map', 'base_footprint', rclpy.time.Time())
            except Exception:  # noqa: BLE001
                rclpy.spin_once(self.node, timeout_sec=0.02)
                continue
            if math.hypot(tr.transform.translation.x - x,
                          tr.transform.translation.y - y) <= tol:
                return True
            rclpy.spin_once(self.node, timeout_sec=0.02)
        return False

    def clear_costmaps(self):
        ok = True
        for cli in (self.clear_global_cli, self.clear_local_cli):
            future = cli.call_async(ClearEntireCostmap.Request())
            rclpy.spin_until_future_complete(self.node, future, timeout_sec=10.0)
            ok = ok and future.done() and future.result() is not None
        return ok

    def wait_costmaps_settled(self, settle_time=0.6):
        """Дать costmap и AMCL один-два цикла обновления после сброса."""
        self._sleep(settle_time)

    def _grid_hit(self, msg, wx, wy, tol, thresh):
        """Есть ли в сетке costmap клетки >= thresh около мировой точки."""
        info = msg.info
        res = info.resolution
        if res <= 0.0:
            return False
        ox = info.origin.position.x
        oy = info.origin.position.y
        ix0 = max(0, int((wx - tol - ox) / res))
        ix1 = min(info.width - 1, int((wx + tol - ox) / res) + 1)
        iy0 = max(0, int((wy - tol - oy) / res))
        iy1 = min(info.height - 1, int((wy + tol - oy) / res) + 1)
        data = msg.data
        for iy in range(iy0, iy1 + 1):
            base = iy * info.width
            for ix in range(ix0, ix1 + 1):
                if data[base + ix] >= thresh:
                    return True
        return False

    def wait_obstacle_detected(self, points, timeout=5.0, tol=0.30, thresh=60):
        """Дождаться, пока неизвестные препятствия попадут в global_costmap.

        Возвращает словарь {имя: bool}; используется как объективная проверка
        того, что опыт действительно проходит в среде с препятствиями.
        Точки дальше obstacle_max_range лидара заведомо не обнаружатся.
        """
        seen = {p['name']: False for p in points}
        if not points:
            return seen
        t_end = sim_now(self.node) + timeout
        t_wall = time.monotonic()
        while sim_now(self.node) < t_end:
            rclpy.spin_once(self.node, timeout_sec=0.05)
            msg = self._last_costmap
            if msg is not None:
                for p in points:
                    if not seen[p['name']] and self._grid_hit(
                            msg, p['x'], p['y'], tol, thresh):
                        seen[p['name']] = True
                if all(seen.values()):
                    break
            if time.monotonic() - t_wall > timeout * 4.0 + 2.0:
                break
        return seen

    # -- навигация ---------------------------------------------------------
    def navigate(self, x, y, yaw, timeout=300.0):
        """Отправить цель и вернуть (status, duration_sim, duration_wall)."""
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = 'map'
        goal.pose.header.stamp = self.node.get_clock().now().to_msg()
        goal.pose.pose.position.x = float(x)
        goal.pose.pose.position.y = float(y)
        goal.pose.pose.orientation.z = math.sin(yaw / 2.0)
        goal.pose.pose.orientation.w = math.cos(yaw / 2.0)

        send_future = self.nav_cli.send_goal_async(goal)
        rclpy.spin_until_future_complete(self.node, send_future, timeout_sec=30.0)
        if not send_future.done() or send_future.result() is None:
            return 'SEND_FAILED', 0.0, 0.0
        goal_handle = send_future.result()
        if not goal_handle.accepted:
            return 'REJECTED', 0.0, 0.0

        t0 = sim_now(self.node)
        wall0 = time.monotonic()

        result_future = goal_handle.get_result_async()
        status = 'TIMEOUT'
        while rclpy.ok() and not result_future.done():
            rclpy.spin_once(self.node, timeout_sec=0.05)
            if sim_now(self.node) - t0 > timeout:
                goal_handle.cancel_goal_async()
                break
            if time.monotonic() - wall0 > timeout * 3.0:
                goal_handle.cancel_goal_async()
                break

        duration_sim = sim_now(self.node) - t0
        duration_wall = time.monotonic() - wall0
        if result_future.done() and result_future.result() is not None:
            status = STATUS_NAMES.get(result_future.result().status, 'UNKNOWN')
        return status, duration_sim, duration_wall
