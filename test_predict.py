import pytest
import numpy as np
import cv2
from unittest.mock import Mock, patch, MagicMock
import sys
import os

# 添加src目录到路径中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from predict import PreModel, xywh2xyxy, xyxy2xywh, NMS, point_reback, detect_postprocess


class TestPreModel:
    """PreModel类的单元测试"""

    @pytest.fixture
    def mock_model(self):
        """创建PreModel的mock实例"""
        with patch('predict.yaml.safe_load') as mock_yaml_load, \
             patch('predict.cv2.dnn.readNetFromONNX') as mock_read_net:
            
            # 模拟配置文件读取
            mock_yaml_load.return_value = {
                "YOLO": {
                    "model_path": "asset/best.onnx",
                    "In_shape": [1, 640, 640, 3]
                }
            }
            
            # 模拟神经网络
            mock_net = Mock()
            mock_read_net.return_value = mock_net
            
            model = PreModel()
            model.net = mock_net  # 替换为mock网络
            
            yield model, mock_net

    def test_init(self, mock_model):
        """测试PreModel初始化"""
        model, mock_net = mock_model
        assert model.in_h == 640
        assert model.in_w == 640
        assert model.net is mock_net

    def test_getPred_normal_input(self, mock_model):
        """测试getPred方法正常输入场景"""
        model, mock_net = mock_model
        
        # 创建模拟输入帧
        frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
        
        # 模拟网络前向传播输出
        mock_output = np.random.rand(5, 8400).astype(np.float32)
        mock_net.forward.return_value = [mock_output.T]
        
        # 模拟blobFromImage
        with patch('predict.cv2.dnn.blobFromImage') as mock_blob:
            mock_blob.return_value = np.random.rand(1, 3, 640, 640).astype(np.float32)
            
            # 模拟后处理函数
            with patch('predict.detect_postprocess') as mock_postprocess:
                mock_postprocess.return_value = np.array([[100, 100, 200, 200, 0.9]])
                
                result = model.getPred(frame)
                
                # 验证方法调用
                mock_blob.assert_called_once()
                mock_net.setInput.assert_called_once()
                mock_net.forward.assert_called_once()
                mock_postprocess.assert_called_once()
                
                assert result is not None
                assert len(result) == 1

    def test_getPred_low_confidence(self, mock_model):
        """测试低置信度过滤"""
        model, mock_net = mock_model
        
        frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
        
        # 创建低置信度输出
        mock_output = np.random.rand(5, 8400) * 0.1  # 所有置信度都很低
        mock_net.forward.return_value = [mock_output.T]
        
        with patch('predict.cv2.dnn.blobFromImage'):
            with patch('predict.detect_postprocess') as mock_postprocess:
                mock_postprocess.return_value = np.array([])  # 空结果
                
                result = model.getPred(frame, conf=0.5)
                assert len(result) == 0

    def test_getPred_custom_conf_iou(self, mock_model):
        """测试自定义置信度和IOU阈值"""
        model, mock_net = mock_model
        
        frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
        mock_output = np.random.rand(5, 8400).astype(np.float32)
        mock_net.forward.return_value = [mock_output.T]
        
        with patch('predict.cv2.dnn.blobFromImage'):
            with patch('predict.detect_postprocess') as mock_postprocess:
                mock_postprocess.return_value = np.array([[50, 50, 150, 150, 0.8]])
                
                result = model.getPred(frame, conf=0.7, iou=0.6)
                
                # 验证后处理函数使用正确的参数
                call_args = mock_postprocess.call_args[0]
                assert call_args[3] == 0.7  # conf_thres
                assert call_args[4] == 0.6  # iou_thres

    def test_getPred_empty_frame(self, mock_model):
        """测试空帧输入"""
        model, mock_net = mock_model
        
        empty_frame = np.array([], dtype=np.uint8).reshape(0, 0, 3)
        
        with pytest.raises(Exception):
            model.getPred(empty_frame)

    def test_getPred_invalid_frame_shape(self, mock_model):
        """测试无效帧形状"""
        model, mock_net = mock_model
        
        # 错误的通道数
        invalid_frame = np.random.randint(0, 255, (480, 640, 1), dtype=np.uint8)
        
        with pytest.raises(Exception):
            model.getPred(invalid_frame)

    def test_getPred_edge_case_resolution(self, mock_model):
        """测试边界分辨率"""
        model, mock_net = mock_model
        
        # 非常小的帧
        small_frame = np.random.randint(0, 255, (32, 32, 3), dtype=np.uint8)
        mock_output = np.random.rand(5, 8400).astype(np.float32)
        mock_net.forward.return_value = [mock_output.T]
        
        with patch('predict.cv2.dnn.blobFromImage'):
            with patch('predict.detect_postprocess'):
                # 应该能正常处理小分辨率
                try:
                    model.getPred(small_frame)
                    assert True
                except Exception:
                    pytest.fail("小分辨率处理失败")

    def test_getPred_large_frame(self, mock_model):
        """测试大分辨率帧"""
        model, mock_net = mock_model
        
        # 大分辨率帧
        large_frame = np.random.randint(0, 255, (1920, 1080, 3), dtype=np.uint8)
        mock_output = np.random.rand(5, 8400).astype(np.float32)
        mock_net.forward.return_value = [mock_output.T]
        
        with patch('predict.cv2.dnn.blobFromImage'):
            with patch('predict.detect_postprocess'):
                # 应该能正常处理大分辨率
                try:
                    model.getPred(large_frame)
                    assert True
                except Exception:
                    pytest.fail("大分辨率处理失败")


class TestUtilityFunctions:
    """工具函数的单元测试"""

    def test_xywh2xyxy(self):
        """测试xywh2xyxy函数"""
        # 正常输入
        boxes = np.array([[50, 50, 100, 100],  # [cx, cy, w, h]
                         [200, 200, 50, 75]])
        
        result = xywh2xyxy(boxes)
        expected = np.array([[0, 0, 100, 100],    # [x1, y1, x2, y2]
                            [175, 162.5, 225, 237.5]])
        
        np.testing.assert_array_almost_equal(result, expected)

    def test_xywh2xyxy_edge_cases(self):
        """测试xywh2xyxy边界情况"""
        # 零宽度和高度
        boxes = np.array([[50, 50, 0, 0]])
        result = xywh2xyxy(boxes)
        expected = np.array([[50, 50, 50, 50]])
        np.testing.assert_array_almost_equal(result, expected)

    def test_xyxy2xywh(self):
        """测试xyxy2xywh函数"""
        boxes = np.array([[0, 0, 100, 100],
                         [175, 162.5, 225, 237.5]])
        
        result = xyxy2xywh(boxes)
        expected = np.array([[0, 0, 100, 100],
                            [175, 162.5, 50, 75]])
        
        np.testing.assert_array_almost_equal(result, expected)

    def test_NMS_normal(self):
        """测试NMS函数正常情况"""
        # 创建重叠的边界框
        dets = np.array([
            [10, 10, 50, 50, 0.9, 0.1],    # 高置信度
            [15, 15, 55, 55, 0.8, 0.2],     # 重叠，较低置信度
            [100, 100, 150, 150, 0.7, 0.3]   # 不重叠
        ])
        
        result = NMS(dets, thresh=0.5, conf=0.5)
        
        # 应该只保留第一个和第三个边界框
        assert len(result) == 2
        assert result[0, 4] == 0.9  # 第一个框的置信度

    def test_NMS_no_overlap(self):
        """测试NMS无重叠情况"""
        dets = np.array([
            [10, 10, 50, 50, 0.9, 0.1],
            [100, 100, 150, 150, 0.8, 0.2]
        ])
        
        result = NMS(dets, thresh=0.5, conf=0.5)
        assert len(result) == 2  # 应该都保留

    def test_NMS_high_threshold(self):
        """测试NMS高阈值"""
        dets = np.array([
            [10, 10, 50, 50, 0.9, 0.1],
            [15, 15, 55, 55, 0.8, 0.2]
        ])
        
        result = NMS(dets, thresh=0.1, conf=0.5)  # 低IOU阈值
        assert len(result) == 1  # 应该只保留一个

    def test_point_reback(self):
        """测试point_reback函数"""
        bboxs = np.array([[0.5, 0.5, 1.0, 1.0]])  # 归一化坐标
        
        result = point_reback(bboxs, model_shape=(640, 640), frame_shape=(320, 240))
        expected = np.array([[160.0, 120.0, 320.0, 240.0]])  # 反归一化后的坐标
        
        np.testing.assert_array_almost_equal(result, expected)

    def test_detect_postprocess_normal(self):
        """测试detect_postprocess正常流程"""
        # 模拟预测输出
        prediction = np.array([
            [0.1, 0.1, 0.2, 0.2, 0.1, 0.9],  # 高类别置信度
            [0.3, 0.3, 0.1, 0.1, 0.8, 0.1],  # 高置信度但坐标无效
            [0.6, 0.6, 0.1, 0.1, 0.1, 0.1]   # 低置信度
        ])
        
        with patch('predict.NMS') as mock_nms, \
             patch('predict.point_reback') as mock_reback:
            
            mock_nms.return_value = np.array([[0.1, 0.1, 0.2, 0.2, 0.1, 0.9]])
            mock_reback.return_value = np.array([[10, 10, 20, 20, 0.9]])
            
            result = detect_postprocess(prediction, [640, 640], [320, 240], 0.5, 0.5)
            
            assert len(result) == 1
            mock_nms.assert_called_once()
            mock_reback.assert_called_once()

    def test_detect_postprocess_no_valid_boxes(self):
        """测试没有有效边界框的情况"""
        prediction = np.array([
            [0.1, 0.1, 0.2, 0.2, 0.1, 0.3],  # 低置信度
            [0.3, 0.3, 0.1, 0.1, 0.2, 0.2]   # 低置信度
        ])
        
        result = detect_postprocess(prediction, [640, 640], [320, 240], 0.8, 0.5)
        assert len(result) == 0

    def test_detect_postprocess_invalid_coordinates(self):
        """测试无效坐标过滤"""
        prediction = np.array([
            [-0.1, 0.1, 0.2, 0.2, 0.1, 0.9],  # 负坐标
            [0.1, -0.1, 0.2, 0.2, 0.1, 0.9],  # 负坐标
            [0.1, 0.1, -0.2, 0.2, 0.1, 0.9],  # 负坐标
            [0.1, 0.1, 0.2, -0.2, 0.1, 0.9],  # 负坐标
            [0.5, 0.5, 0.1, 0.1, 0.1, 0.9]    # 有效坐标
        ])
        
        result = detect_postprocess(prediction, [640, 640], [320, 240], 0.5, 0.5)
        assert len(result) == 1  # 只应该保留最后一个有效框


if __name__ == "__main__":
    pytest.main([__file__, "-v"])