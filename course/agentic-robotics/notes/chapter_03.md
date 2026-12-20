# 编排

## 三种编排方式

|  | 由代码编排 | 由大模型编排 | 大模型每次给出一段 |
| --- | --- | --- | --- |
| 顺序在什么时候确定 | 写程序时 | 执行中，每次确定一个步骤 | 执行中，每次确定一段 |
| 速度和开销 | 最快，不调用大模型 | 最慢，每个步骤都要等大模型 | 介于两者之间 |
| 遇到没有预料到的情况 | 程序里没有写的便无法处理 | 下一个步骤就可以调整 | 一段执行完以后才能调整 |

![编排](assets/bianpai.png)

## Experiments

* 顺序脚本

```
robot=so101  task=stack  seed=51
  0.60 s  set_gripper(open)
          返回 0.0716
          观测 {"gripper_position": [0.1885, -0.0084, 0.0893], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.0159], "green": [0.1404, 0.0978, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  3.10 s  move_gripper(0.0998, 0.1554, 0.06, 1.8282)
          返回 0.0001
          观测 {"gripper_position": [0.0998, 0.1553, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.0159], "green": [0.1404, 0.0978, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  3.83 s  move_gripper(0.0998, 0.1554, 0.012, 1.8282)
          返回 0.009
          观测 {"gripper_position": [0.1013, 0.1606, 0.0192], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1418, 0.0995, 0.0118], "blue": [0.1559, -0.1326, 0.0159]}
  4.43 s  set_gripper(close)
          返回 0.033
          观测 {"gripper_position": [0.0997, 0.1553, 0.0119], "gripper_width": 0.033}
          blocks {"red": [0.0992, 0.1572, 0.0169], "green": [0.1489, 0.1168, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  5.16 s  move_gripper(0.0998, 0.1554, 0.06)
          返回 0.0001
          观测 {"gripper_position": [0.0998, 0.1553, 0.0599], "gripper_width": 0.0324}
          blocks {"red": [0.0994, 0.1576, 0.065], "green": [0.1489, 0.1168, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  6.25 s  move_gripper(0.1404, 0.0978, 0.06)
          返回 0.0001
          观测 {"gripper_position": [0.1404, 0.0978, 0.0599], "gripper_width": 0.0322}
          blocks {"red": [0.14, 0.1002, 0.065], "green": [0.1489, 0.1168, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  6.64 s  move_gripper(0.1404, 0.0978, 0.046)
          返回 0.0001
          观测 {"gripper_position": [0.1404, 0.0978, 0.0459], "gripper_width": 0.0322}
          blocks {"red": [0.14, 0.1001, 0.0509], "green": [0.1489, 0.1168, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  7.24 s  set_gripper(open)
          返回 0.0716
          观测 {"gripper_position": [0.1404, 0.0978, 0.0459], "gripper_width": 0.0716}
          blocks {"red": [0.1493, 0.0796, 0.0159], "green": [0.1489, 0.1168, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  7.78 s  move_gripper(0.1404, 0.0978, 0.075)
          返回 0.0001
          观测 {"gripper_position": [0.1404, 0.0978, 0.0749], "gripper_width": 0.0716}
          blocks {"red": [0.1493, 0.0796, 0.0159], "green": [0.1489, 0.1168, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  9.53 s  rest()
          返回 "ok"
          观测 {"gripper_position": [0.1885, -0.0084, 0.0893], "gripper_width": 0.0716}
          blocks {"red": [0.1493, 0.0796, 0.0159], "green": [0.1489, 0.1168, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
```

* 反馈编排

```
robot=so101  task=stack  seed=51
  0.00 s  决定  定位
  0.00 s  1  locate(color=red)
          返回 {"accepted": true, "finished": true, "x": 0.0998, "y": 0.1554, "z": 0.016, "yaw": 1.8282}
          观测 {"gripper_position": [0.1886, -0.0084, 0.0894], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.016], "green": [0.1404, 0.0978, 0.016], "blue": [0.1559, -0.1326, 0.016]}
  0.00 s  决定  定位
  0.00 s  2  locate(color=green)
          返回 {"accepted": true, "finished": true, "x": 0.1404, "y": 0.0978, "z": 0.016, "yaw": -0.6094}
          观测 {"gripper_position": [0.1886, -0.0084, 0.0894], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.016], "green": [0.1404, 0.0978, 0.016], "blue": [0.1559, -0.1326, 0.016]}
  0.00 s  决定  抓起红色积木
  0.60 s  3  set_gripper(state=open)
          返回 {"accepted": true, "finished": true, "width": 0.0716}
          观测 {"gripper_position": [0.1885, -0.0084, 0.0893], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.0159], "green": [0.1404, 0.0978, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  0.60 s  决定  抓起红色积木
  3.10 s  4  move_gripper(x=0.0998, y=0.1554, z=0.06, yaw=1.8282)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.0998, 0.1553, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.0159], "green": [0.1404, 0.0978, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  3.10 s  决定  抓起红色积木
  3.83 s  5  move_gripper(x=0.0998, y=0.1554, z=0.012, yaw=1.8282)
          返回 {"accepted": true, "finished": true, "reached": false, "position_error":0.009}
          观测 {"gripper_position": [0.1013, 0.1606, 0.0192], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1418, 0.0995, 0.0118], "blue": [0.1559, -0.1326, 0.0159]}
  3.83 s  决定  抓起红色积木
  4.56 s  6  move_gripper(x=0.0998, y=0.1554, z=0.06)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.0998, 0.1553, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  4.56 s  决定  抓起红色积木
  4.56 s  7  locate(color=red)
          返回 {"accepted": true, "finished": true, "x": 0.0998, "y": 0.1553, "z": 0.0159, "yaw": 1.8285}
          观测 {"gripper_position": [0.0998, 0.1553, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  4.56 s  决定  抓起红色积木
  4.82 s  8  move_gripper(x=0.0998, y=0.1553, z=0.06, yaw=-2.8839)
          返回 {"accepted": true, "finished": true, "reached": false, "position_error":0.0056}
          观测 {"gripper_position": [0.1006, 0.1498, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  4.82 s  决定  抓起红色积木
  5.62 s  9  move_gripper(x=0.0998, y=0.1553, z=0.012, yaw=-2.8839)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.0998, 0.1552, 0.0119], "gripper_width": 0.0716}
          blocks {"red": [0.1, 0.1554, 0.0159], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  5.62 s  决定  抓起红色积木
  6.22 s  10  set_gripper(state=close)
          返回 {"accepted": true, "finished": true, "width": 0.033}
          观测 {"gripper_position": [0.0998, 0.1555, 0.0121], "gripper_width": 0.033}
          blocks {"red": [0.0981, 0.1546, 0.0158], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  6.22 s  决定  抓起红色积木
  6.96 s  11  move_gripper(x=0.0998, y=0.1553, z=0.06)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.0998, 0.1552, 0.0599], "gripper_width": 0.0324}
          blocks {"red": [0.0977, 0.1547, 0.0636], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  6.96 s  决定  放到绿色积木上
  8.04 s  12  move_gripper(x=0.1404, y=0.0978, z=0.06)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.1404, 0.0978, 0.0599], "gripper_width": 0.0322}
          blocks {"red": [0.1383, 0.0971, 0.0636], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  8.04 s  决定  放到绿色积木上
  8.44 s  13  move_gripper(x=0.1404, y=0.0978, z=0.046)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.1404, 0.0978, 0.0459], "gripper_width": 0.0322}
          blocks {"red": [0.1383, 0.097, 0.0495], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  8.44 s  决定  放到绿色积木上
  9.04 s  14  set_gripper(state=open)
          返回 {"accepted": true, "finished": true, "width": 0.0716}
          观测 {"gripper_position": [0.1404, 0.0978, 0.0459], "gripper_width": 0.0716}
          blocks {"red": [0.1405, 0.0983, 0.0477], "green": [0.1426, 0.0971, 0.0158], "blue": [0.1559, -0.1326, 0.0159]}
  9.04 s  决定  放到绿色积木上
  9.57 s  15  move_gripper(x=0.1404, y=0.0978, z=0.075)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.1404, 0.0978, 0.0749], "gripper_width": 0.0716}
          blocks {"red": [0.1405, 0.0983, 0.0477], "green": [0.1426, 0.0971, 0.0158], "blue": [0.1559, -0.1326, 0.0159]}
  9.57 s  决定  收回
 11.32 s  16  rest()
          返回 {"accepted": true, "finished": true}
          观测 {"gripper_position": [0.1885, -0.0084, 0.0893], "gripper_width": 0.0716}
          blocks {"red": [0.1405, 0.0983, 0.0477], "green": [0.1426, 0.0971, 0.0158], "blue": [0.1559, -0.1326, 0.0159]}
 11.32 s  决定  各个阶段都已完成
 11.32 s  结束  done  各个阶段都已完成
```

从上面执行记录可知，第 3.83 s 和 4.82 s 的执行反馈改变了下一步。

* 重放记录

```
robot=so101  task=stack  seed=2
  0.00 s  决定    用时 1.25 s
  0.00 s  1  locate(color=red)
          返回 {"accepted": true, "finished": true, "x": 0.1546, "y": -0.0829, "z": 0.016, "yaw": 1.9743}
          观测 {"gripper_position": [0.1886, -0.0084, 0.0894], "gripper_width": 0.0716}
          blocks {"red": [0.1546, -0.0829, 0.016], "green": [0.1637, 0.0408, 0.016], "blue": [0.0802, -0.1527, 0.016]}
  0.00 s  决定    用时 1.36 s
  0.00 s  2  locate(color=green)
          返回 {"accepted": true, "finished": true, "x": 0.1637, "y": 0.0408, "z": 0.016, "yaw": 1.4361}
          观测 {"gripper_position": [0.1886, -0.0084, 0.0894], "gripper_width": 0.0716}
          blocks {"red": [0.1546, -0.0829, 0.016], "green": [0.1637, 0.0408, 0.016], "blue": [0.0802, -0.1527, 0.016]}
  0.00 s  决定  先张开夹爪，然后移动到红色积木上方。  用时 1.12 s
  0.60 s  3  set_gripper(state=open)
          返回 {"accepted": true, "finished": true, "width": 0.0716}
          观测 {"gripper_position": [0.1885, -0.0084, 0.0893], "gripper_width": 0.0716}
          blocks {"red": [0.1546, -0.0829, 0.0159], "green": [0.1637, 0.0408, 0.0159], "blue": [0.0802, -0.1527, 0.0159]}
  0.60 s  决定    用时 1.17 s
  2.09 s  4  move_gripper(x=0.1546, y=-0.0829, yaw=1.9743, z=0.06)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.1545, -0.0829, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.1546, -0.0829, 0.0159], "green": [0.1637, 0.0408, 0.0159], "blue": [0.0802, -0.1527, 0.0159]}
  2.09 s  决定  下降到抓取高度：  用时 1.33 s
  2.82 s  5  move_gripper(x=0.1546, y=-0.0829, yaw=1.9743, z=0.012)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.1545, -0.0828, 0.0119], "gripper_width": 0.0716}
          blocks {"red": [0.1547, -0.0832, 0.0159], "green": [0.1637, 0.0408, 0.0159], "blue": [0.0802, -0.1527, 0.0159]}
  2.82 s  决定    用时 1.17 s
  3.42 s  6  set_gripper(state=close)
          返回 {"accepted": true, "finished": true, "width": 0.033}
          观测 {"gripper_position": [0.1547, -0.0829, 0.0121], "gripper_width": 0.033}
          blocks {"red": [0.1536, -0.0814, 0.0158], "green": [0.1637, 0.0408, 0.0159], "blue": [0.0802, -0.1527, 0.0159]}
  3.42 s  决定  Red 已被夹住。现在将其移动到绿色积木上方，并降低到其顶面 + 0.014 m = 0.046 m 的位置。  用时 1.5 s
  5.55 s  7  move_gripper(x=0.1637, y=0.0408, z=0.07)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.1636, 0.0408, 0.0699], "gripper_width": 0.0322}
          blocks {"red": [0.1625, 0.0427, 0.0736], "green": [0.1637, 0.0408, 0.0159], "blue": [0.0802, -0.1527, 0.0159]}
  5.55 s  决定    用时 1.07 s
  5.55 s  8  move_gripper(x=0.1637, y=0.0408, z=0.03, yaw=1.4361)
          返回 {"accepted": false, "reason": "夹爪闭合时不能下降到 0.04 米以下，先张开夹爪"}
          观测 {"gripper_position": [0.1636, 0.0408, 0.0699], "gripper_width": 0.0322}
          blocks {"red": [0.1625, 0.0427, 0.0736], "green": [0.1637, 0.0408, 0.0159], "blue": [0.0802, -0.1527, 0.0159]}
  5.55 s  决定    用时 1.57 s
  6.04 s  9  move_gripper(x=0.1637, y=0.0408, yaw=1.4361, z=0.046)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.1636, 0.0408, 0.0459], "gripper_width": 0.0322}
          blocks {"red": [0.1633, 0.043, 0.0494], "green": [0.1637, 0.0408, 0.0159], "blue": [0.0802, -0.1527, 0.0159]}
  6.04 s  决定  夹爪已到绿块上方 z = 0.046（绿块顶面 0.032 + 0.014），现在张开夹爪放积木。  用时 2.22 s
  6.64 s  10  set_gripper(state=open)
          返回 {"accepted": true, "finished": true, "width": 0.0716}
          观测 {"gripper_position": [0.1636, 0.0408, 0.0459], "gripper_width": 0.0716}
          blocks {"red": [0.1636, 0.0406, 0.0477], "green": [0.1637, 0.0408, 0.0158], "blue": [0.0802, -0.1527, 0.0159]}
  6.64 s  决定  红色积木已放到绿色积木上，现在抬高夹爪并收回。  用时 1.32 s
  7.18 s  11  move_gripper(x=0.1637, y=0.0408, z=0.075)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.1636, 0.0408, 0.0749], "gripper_width": 0.0716}
          blocks {"red": [0.1636, 0.0406, 0.0477], "green": [0.1637, 0.0408, 0.0158], "blue": [0.0802, -0.1527, 0.0159]}
  7.18 s  决定    用时 0.96 s
  8.94 s  12  rest()
          返回 {"accepted": true, "finished": true}
          观测 {"gripper_position": [0.1885, -0.0084, 0.0893], "gripper_width": 0.0716}
          blocks {"red": [0.1636, 0.0406, 0.0477], "green": [0.1637, 0.0408, 0.0158], "blue": [0.0802, -0.1527, 0.0159]}
  8.94 s  决定  红色积木已抓取并放置到绿色积木上，机械臂已收回。  用时 1.17 s
  8.94 s  结束  done  红色积木已抓取并放置到绿色积木上，机械臂已收回。
```

* 预算耗尽的记录

```
robot=so101  task=stack  seed=51
  0.00 s  决定  定位
  0.00 s  1  locate(color=red)
          返回 {"accepted": true, "finished": true, "x": 0.0998, "y": 0.1554, "z": 0.016, "yaw": 1.8282}
          观测 {"gripper_position": [0.1886, -0.0084, 0.0894], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.016], "green": [0.1404, 0.0978, 0.016], "blue": [0.1559, -0.1326, 0.016]}
  0.00 s  决定  定位
  0.00 s  2  locate(color=green)
          返回 {"accepted": true, "finished": true, "x": 0.1404, "y": 0.0978, "z": 0.016, "yaw": -0.6094}
          观测 {"gripper_position": [0.1886, -0.0084, 0.0894], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.016], "green": [0.1404, 0.0978, 0.016], "blue": [0.1559, -0.1326, 0.016]}
  0.00 s  决定  抓起红色积木
  0.60 s  3  set_gripper(state=open)
          返回 {"accepted": true, "finished": true, "width": 0.0716}
          观测 {"gripper_position": [0.1885, -0.0084, 0.0893], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.0159], "green": [0.1404, 0.0978, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  0.60 s  决定  抓起红色积木
  3.10 s  4  move_gripper(x=0.0998, y=0.1554, z=0.06, yaw=1.8282)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.0998, 0.1553, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1554, 0.0159], "green": [0.1404, 0.0978, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  3.10 s  决定  抓起红色积木
  3.83 s  5  move_gripper(x=0.0998, y=0.1554, z=0.012, yaw=1.8282)
          返回 {"accepted": true, "finished": true, "reached": false, "position_error":0.009}
          观测 {"gripper_position": [0.1013, 0.1606, 0.0192], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1418, 0.0995, 0.0118], "blue": [0.1559, -0.1326, 0.0159]}
  3.83 s  决定  抓起红色积木
  4.56 s  6  move_gripper(x=0.0998, y=0.1554, z=0.06)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.0998, 0.1553, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  4.56 s  决定  抓起红色积木
  4.56 s  7  locate(color=red)
          返回 {"accepted": true, "finished": true, "x": 0.0998, "y": 0.1553, "z": 0.0159, "yaw": 1.8285}
          观测 {"gripper_position": [0.0998, 0.1553, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  4.56 s  决定  抓起红色积木
  4.82 s  8  move_gripper(x=0.0998, y=0.1553, z=0.06, yaw=-2.8839)
          返回 {"accepted": true, "finished": true, "reached": false, "position_error":0.0056}
          观测 {"gripper_position": [0.1006, 0.1498, 0.0599], "gripper_width": 0.0716}
          blocks {"red": [0.0998, 0.1553, 0.0159], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  4.82 s  决定  抓起红色积木
  5.62 s  9  move_gripper(x=0.0998, y=0.1553, z=0.012, yaw=-2.8839)
          返回 {"accepted": true, "finished": true, "reached": true, "position_error": 0.0001}
          观测 {"gripper_position": [0.0998, 0.1552, 0.0119], "gripper_width": 0.0716}
          blocks {"red": [0.1, 0.1554, 0.0159], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  5.62 s  决定  抓起红色积木
  6.22 s  10  set_gripper(state=close)
          返回 {"accepted": true, "finished": true, "width": 0.033}
          观测 {"gripper_position": [0.0998, 0.1555, 0.0121], "gripper_width": 0.033}
          blocks {"red": [0.0981, 0.1546, 0.0158], "green": [0.1426, 0.0971, 0.0159], "blue": [0.1559, -0.1326, 0.0159]}
  6.22 s  结束  budget  用完了 10 轮的预算
```

预算用完退出时，循环不会自动收回机械臂，夹爪直接夹着红色积木停在原地，尚未抬起。
