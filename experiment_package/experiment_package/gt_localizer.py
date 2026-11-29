"""Локализация по ground truth Gazebo для эксперимента HW5.

Почему не AMCL и не одометрия:
  * AMCL в длинном коридоре полигона теряет гипотезу и «съезжает» на метры
    (замер: x = 11.18 м при истинной 2.73 м);
  * одометрия дифференциального привода интегрирует заданные скорости колёс,
    поэтому накапливает ошибку всякий раз, когда робот упирается в стену
    (замер: odom ушёл на y = 22.7 м, map->base ошибался на 7.6 м, после чего
    costmap оказывалась засорена отметками скана в неверных местах и
    планировщик отвечал «no valid path found»).

Предмет работы — влияние скорости на время навигации, а не качество оценки
позы, поэтому в симуляции корректно взять точную позу из Gazebo: это убирает
посторонний фактор и делает опыт воспроизводимым.

Поза робота приходит мостом ros_gz_bridge
(/world/arena/dynamic_pose/info -> tf2_msgs/msg/TFMessage, топик gt_pose).
Кадр map совпадает с кадром world полигона — проверено по статической карте:
занятые клетки лежат в x -0.175..11.175, y -0.175..7.675, то есть ровно на
стенах мира.

Каждый такт узел публикует map->odom:
    T(map<-odom) = T(map<-base)_gt * T(odom<-base)_ros^-1,
поэтому map->base_footprint для потребителей Nav2 всегда равен истинной позе.
Ошибка одометрии при этом не влияет на результат: она целиком уходит в
map->odom.
"""
import math

import rclpy
from geometry_msgs.msg import TransformStamped
from rclpy.node import Node
from rclpy.time import Time
from tf2_msgs.msg import TFMessage
from tf2_ros import Buffer, TransformBroadcaster, TransformListener


class GtLocalizer(Node):

    def __init__(self):
        super().__init__('gt_localizer')
        self.declare_parameter('map_frame', 'map')
        self.declare_parameter('odom_frame', 'odom')
        self.declare_parameter('base_frame', 'base_footprint')
        self.declare_parameter('pose_topic', 'gt_pose')
        self.declare_parameter('rate', 50.0)

        self.map_frame = self.get_parameter('map_frame').value
        self.odom_frame = self.get_parameter('odom_frame').value
        self.base_frame = self.get_parameter('base_frame').value
        topic = self.get_parameter('pose_topic').value
        rate = float(self.get_parameter('rate').value)

        self.buf = Buffer(node=self)
        self.listener = TransformListener(self.buf, self)
        self.br = TransformBroadcaster(self)
        self.gt = None            # (x, y, yaw) истинная поза в кадре map
        self.create_subscription(TFMessage, topic, self.on_poses, 10)
        self.create_timer(1.0 / rate, self.tick)
        self.get_logger().info(
            f'локализация по ground truth: {topic} -> {self.map_frame}'
            f'<-{self.odom_frame} ({rate:.0f} Гц)')

    def on_poses(self, msg):
        """Взять позу самого робота из вектора поз.

        Мост Pose_V -> TFMessage не переносит имена кадров, поэтому модель
        опознаётся по высоте: у модели и её корневого линка z = 0, у колёс
        z = 0.16 м.
        """
        for tr in msg.transforms:
            if abs(tr.transform.translation.z) < 0.05:
                q = tr.transform.rotation
                yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                                 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
                self.gt = (tr.transform.translation.x,
                           tr.transform.translation.y, yaw)
                return

    def tick(self):
        if self.gt is None:
            return
        try:
            tr = self.buf.lookup_transform(self.odom_frame, self.base_frame, Time())
        except Exception:  # noqa: BLE001  (одометрия ещё не пришла)
            return
        ox = tr.transform.translation.x
        oy = tr.transform.translation.y
        q = tr.transform.rotation
        oyaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y),
                          1.0 - 2.0 * (q.y * q.y + q.z * q.z))

        gx, gy, gyaw = self.gt
        d = gyaw - oyaw
        cd, sd = math.cos(d), math.sin(d)

        out = TransformStamped()
        out.header.stamp = self.get_clock().now().to_msg()
        out.header.frame_id = self.map_frame
        out.child_frame_id = self.odom_frame
        out.transform.translation.x = gx - (cd * ox - sd * oy)
        out.transform.translation.y = gy - (sd * ox + cd * oy)
        out.transform.rotation.z = math.sin(d / 2.0)
        out.transform.rotation.w = math.cos(d / 2.0)
        self.br.sendTransform(out)


def main():
    rclpy.init()
    node = GtLocalizer()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
