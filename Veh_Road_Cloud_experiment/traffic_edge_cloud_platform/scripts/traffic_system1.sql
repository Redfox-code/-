/*
 Navicat Premium Data Transfer

 Source Server         : 1
 Source Server Type    : MySQL
 Source Server Version : 80018 (8.0.18)
 Source Host           : localhost:3306
 Source Schema         : traffic_system

 Target Server Type    : MySQL
 Target Server Version : 80018 (8.0.18)
 File Encoding         : 65001

 Date: 30/12/2025 20:10:23
*/

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ----------------------------
-- Table structure for frames
-- ----------------------------
DROP TABLE IF EXISTS `frames`;
CREATE TABLE `frames`  (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `source` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '数据来源标识',
  `frame_id` bigint(20) NOT NULL COMMENT '帧序号',
  `sim_time` float NOT NULL COMMENT '仿真时间',
  `step_length` float NULL DEFAULT NULL COMMENT '仿真步长',
  `sent_ts_ms` bigint(20) NULL DEFAULT NULL COMMENT '发送时间戳(毫秒)',
  `raw_json` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL COMMENT '原始JSON数据',
  `recv_ts` timestamp(3) NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '接收时间',
  `is_valid` tinyint(1) NULL DEFAULT 1 COMMENT '是否有效',
  `drop_reason` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '丢弃原因',
  `vehicle_count` int(11) NULL DEFAULT 0 COMMENT '车辆数量',
  `tls_count` int(11) NULL DEFAULT 0 COMMENT '信号灯数量',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_source_frame`(`source` ASC, `frame_id` ASC) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 363 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for tls
-- ----------------------------
DROP TABLE IF EXISTS `tls`;
CREATE TABLE `tls`  (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `source` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `tls_id` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '信号灯ID',
  `last_frame_id` bigint(20) NULL DEFAULT NULL COMMENT '最后出现的帧ID',
  `last_sim_time` float NULL DEFAULT NULL COMMENT '最后出现的仿真时间',
  `phase` int(11) NULL DEFAULT NULL COMMENT '相位编号',
  `state` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '灯色状态字符串',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_source_tls`(`source` ASC, `tls_id` ASC) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 361 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for tls_history
-- ----------------------------
DROP TABLE IF EXISTS `tls_history`;
CREATE TABLE `tls_history`  (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `source` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `frame_id` bigint(20) NOT NULL,
  `sim_time` float NOT NULL,
  `tls_id` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `phase` int(11) NOT NULL,
  `state` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `phase_remaining` float NULL DEFAULT NULL COMMENT '剩余时间',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_source_frame_tls`(`source` ASC, `frame_id` ASC, `tls_id` ASC) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 361 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for tls_lane_state
-- ----------------------------
DROP TABLE IF EXISTS `tls_lane_state`;
CREATE TABLE `tls_lane_state`  (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `source` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `frame_id` bigint(20) NOT NULL,
  `sim_time` float NOT NULL,
  `tls_id` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `from_lane` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '进口车道ID',
  `lane_color` char(1) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '车道灯色(r/g/y)',
  `phase_remaining` float NULL DEFAULT NULL COMMENT '剩余时间',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_source_frame_tls_lane`(`source` ASC, `frame_id` ASC, `tls_id` ASC, `from_lane` ASC) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 1 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

-- ----------------------------
-- Table structure for vehicles
-- ----------------------------
DROP TABLE IF EXISTS `vehicles`;
CREATE TABLE `vehicles`  (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `source` varchar(50) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `veh_id` varchar(100) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL COMMENT '车辆ID',
  `last_frame_id` bigint(20) NULL DEFAULT NULL COMMENT '最后出现的帧ID',
  `last_sim_time` float NULL DEFAULT NULL COMMENT '最后出现的仿真时间',
  `x` float NULL DEFAULT NULL COMMENT 'x坐标',
  `y` float NULL DEFAULT NULL COMMENT 'y坐标',
  `speed` float NULL DEFAULT NULL COMMENT '速度(m/s)',
  `lane` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '车道ID',
  `road` varchar(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NULL DEFAULT NULL COMMENT '路段ID',
  `birth_sim_time` float NULL DEFAULT NULL COMMENT '生成时间',
  `last_seen_sim_time` float NULL DEFAULT NULL COMMENT '最后出现时间',
  `death_sim_time` float NULL DEFAULT NULL COMMENT '消失时间',
  `is_active` tinyint(1) NULL DEFAULT 1 COMMENT '是否活跃',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE INDEX `uk_source_veh`(`source` ASC, `veh_id` ASC) USING BTREE
) ENGINE = InnoDB AUTO_INCREMENT = 29927 CHARACTER SET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci ROW_FORMAT = Dynamic;

SET FOREIGN_KEY_CHECKS = 1;
