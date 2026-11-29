"""Управление Gazebo через мост сервисов create / remove / set_pose.

Прямой gz-transport из Python в этом окружении недоступен (нет биндинга
gz.transport13), поэтому те же сервисы Gazebo проброшены в ROS через
ros_gz_bridge (см. launch/experiment.launch.py).
"""
import math

import rclpy
from ros_gz_interfaces.msg import Entity
from ros_gz_interfaces.srv import DeleteEntity, SetEntityPose, SpawnEntity


class GazeboControl:

    def __init__(self, node, world='arena', timeout=20.0):
        self.node = node
        self.timeout = timeout
        self.create_cli = node.create_client(SpawnEntity, f'/world/{world}/create')
        self.remove_cli = node.create_client(DeleteEntity, f'/world/{world}/remove')
        self.set_pose_cli = node.create_client(SetEntityPose, f'/world/{world}/set_pose')

    # -- общий вызов -------------------------------------------------------
    def _call(self, client, request, timeout=None):
        timeout = self.timeout if timeout is None else timeout
        if not client.wait_for_service(timeout_sec=timeout):
            self.node.get_logger().error(
                f'Сервис {client.srv_name} недоступен')
            return False
        future = client.call_async(request)
        rclpy.spin_until_future_complete(self.node, future, timeout_sec=timeout)
        if not future.done() or future.result() is None:
            self.node.get_logger().error(f'Вызов {client.srv_name} не завершился')
            return False
        return bool(future.result().success)

    def wait_for_services(self):
        for cli in (self.create_cli, self.remove_cli, self.set_pose_cli):
            if not cli.wait_for_service(timeout_sec=self.timeout):
                return False
        return True

    # -- операции ----------------------------------------------------------
    def spawn_obstacle(self, name, x, y, sdf):
        req = SpawnEntity.Request()
        req.entity_factory.name = name
        req.entity_factory.sdf = sdf
        req.entity_factory.pose.position.x = float(x)
        req.entity_factory.pose.position.y = float(y)
        req.entity_factory.pose.position.z = 0.0
        req.entity_factory.pose.orientation.w = 1.0
        return self._call(self.create_cli, req)

    def remove_obstacle(self, name):
        req = DeleteEntity.Request()
        req.entity.name = name
        req.entity.type = Entity.MODEL
        return self._call(self.remove_cli, req)

    def move_robot(self, name, x, y, yaw):
        req = SetEntityPose.Request()
        req.entity.name = name
        req.entity.type = Entity.MODEL
        req.pose.position.x = float(x)
        req.pose.position.y = float(y)
        req.pose.position.z = 0.0
        req.pose.orientation.z = math.sin(yaw / 2.0)
        req.pose.orientation.w = math.cos(yaw / 2.0)
        return self._call(self.set_pose_cli, req)
