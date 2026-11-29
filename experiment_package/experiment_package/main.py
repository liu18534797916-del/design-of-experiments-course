"""Точка входа узла эксперимента HW5.

Примеры:
    ros2 run experiment_package run_experiment --out ~/hw5_results/experiment.csv
    ros2 run experiment_package run_experiment --limit 3        # дымовой прогон
    ros2 run experiment_package run_experiment --retry-failed   # докатка неудачных
"""
import argparse
import os
import sys

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter

from .experiment import Experiment


def parse_args(argv):
    parser = argparse.ArgumentParser(description='HW5 experiment runner')
    parser.add_argument('--out', default=os.path.expanduser('~/hw5_results/experiment.csv'),
                        help='CSV с результатами')
    parser.add_argument('--reps', type=int, default=10, help='повторов на комбинацию')
    parser.add_argument('--limit', type=int, default=0, help='ограничить число опытов')
    parser.add_argument('--retry-failed', action='store_true',
                        help='переделать опыты со статусом != SUCCEEDED')
    parser.add_argument('--only-combo', type=int, default=None,
                        help='выполнить только одну комбинацию плана (для тестов)')
    parser.add_argument('--namespace', default='scout', help='пространство имён робота')
    parser.add_argument('--timeout', type=float, default=90.0,
                        help='таймаут одной навигации, с модельного времени')
    return parser.parse_args(argv)


def _ros_args(namespace):
    """Глобальные ремапы TF: tf2_ros Python слушает абсолютные /tf и /tf_static,
    а стек робота публикует их в /<namespace>/tf (см. scout_control/launch)."""
    return ['--ros-args',
            '-r', f'/tf:=/{namespace}/tf',
            '-r', f'/tf_static:=/{namespace}/tf_static']


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])

    rclpy.init(args=_ros_args(args.namespace))
    node = Node('experiment', namespace=args.namespace,
                parameter_overrides=[Parameter('use_sim_time', Parameter.Type.BOOL, True)])

    experiment = Experiment(node, out_csv=args.out, reps=args.reps,
                            timeout=args.timeout, namespace=args.namespace)

    try:
        if not experiment.wait_ready():
            node.get_logger().error('Стенд не готов: проверьте launch experiment.launch.py')
            return 1
        experiment.run(limit=args.limit or None, retry_failed=args.retry_failed,
                       only_combo=args.only_combo)
    except KeyboardInterrupt:
        node.get_logger().warn('Прервано пользователем, результаты сохранены построчно')
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    return 0
