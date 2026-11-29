import os
from glob import glob

from setuptools import find_packages, setup

package_name = 'experiment_package'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
         ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        (os.path.join('share', package_name, 'worlds'), glob('worlds/*.world')),
        (os.path.join('share', package_name, 'maps'), glob('maps/*')),
        (os.path.join('share', package_name, 'models'), glob('models/*.sdf')),
        (os.path.join('share', package_name, 'tools'), glob('tools/*.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Liu Shuaishuai',
    maintainer_email='aneremin@it.kfu.ru',
    description='HW5 (topic 2): DWB speed limits vs navigation time with unknown obstacles',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'run_experiment = experiment_package.main:main',
            'gt_localizer = experiment_package.gt_localizer:main',
        ],
    },
)
