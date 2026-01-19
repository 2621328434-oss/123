import cv2
import numpy as np

import yaml

colors = [
    (255, 0, 0),
    (0, 255, 0),
    (0, 0, 255),
    (255, 255, 0),
    (255, 0, 255),
    (0, 255, 255),
]


class PreModel:
    def __init__(self):
        modelpath = yaml.safe_load(open("asset/cfg.yaml", "r"))["YOLO"]["model_path"]
        Inshape = yaml.safe_load(open("asset/cfg.yaml", "r"))["YOLO"]["In_shape"]
        self.net = cv2.dnn.readNetFromONNX(modelpath)
        self.in_h = Inshape[1]
        self.in_w = Inshape[2]

    def getPred(self, frame, conf=0.4, iou=0.45):
        blob = cv2.dnn.blobFromImage(
            frame, 1 / 255.0, (self.in_h, self.in_w), (20, 30, 40), True, False
        )
        self.net.setInput(blob)
        pred: np.ndarray = self.net.forward()[0].T
        pred = detect_postprocess(
            pred, [self.in_w, self.in_h], frame.shape[0:2], conf, iou
        )
        return pred

    def cutImg(self, frame, preds):
        imgs = []
        for pred in preds:
            img = frame[int(pred[1]) : int(pred[3]), int(pred[0]) : int(pred[2])]
            imgs.append(img)
        return imgs

    def draw(self, frame, preds):
        for pred in preds:
            cv2.rectangle(
                frame,
                (int(pred[0]), int(pred[1])),
                (int(pred[2]), int(pred[3])),
                colors[pred[4:].argmax()],
                2,
            )  # 添加颜色和线宽参数
            cv2.putText(
                frame,
                "awa",
                (int(pred[0]), int(pred[1]) - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                colors[pred[4:].argmax()],
                2,
            )
        return frame


def xywh2xyxy(x):
    """
    Box (center x, center y, width, height) to (x1, y1, x2, y2)
    """
    y = np.copy(x)
    y[:, 0] = x[:, 0] - x[:, 2] / 2  # top left x
    y[:, 1] = x[:, 1] - x[:, 3] / 2  # top left y
    y[:, 2] = x[:, 0] + x[:, 2] / 2  # bottom right x
    y[:, 3] = x[:, 1] + x[:, 3] / 2  # bottom right y
    return y


def xyxy2xywh(box):
    box[:, 2:] = box[:, 2:] - box[:, :2]
    return box


def NMS(dets, thresh, conf):
    keep = []
    x1 = dets[:, 0]
    y1 = dets[:, 1]
    x2 = dets[:, 2]
    y2 = dets[:, 3]
    areas = (y2 - y1 + 1) * (x2 - x1 + 1)
    for i in range(dets.shape[1] - 4):
        scores = dets[dets[:, i + 4] > conf][:, i + 4]
        if scores.size == 0:
            continue
        index = scores.argsort()[::-1]
        while index.size > 0:
            i = index[0]  # every time the first is the biggst, and add it directly
            keep.append(i)
            x11 = np.maximum(x1[i], x1[index[1:]])  # calculate the points of overlap
            y11 = np.maximum(y1[i], y1[index[1:]])
            x22 = np.minimum(x2[i], x2[index[1:]])
            y22 = np.minimum(y2[i], y2[index[1:]])
            w = np.maximum(0, x22 - x11 + 1)  # the weights of overlap
            h = np.maximum(0, y22 - y11 + 1)  # the height of overlap
            overlaps = w * h
            ious = overlaps / (areas[i] + areas[index[1:]] - overlaps)
            idx = np.where(ious <= thresh)[0]
            index = index[idx + 1]  # because index start from 1
    return dets[keep]


def point_reback(bboxs, model_shape=(640, 640), frame_shape=(640, 640)):
    # r=min(model_shape[0]/frame_shape[0],model_shape[1]/frame_shape[1])
    # new_unpad = int(round(frame_shape[1] * r)), int(round(frame_shape[0] * r))
    # dw, dh = model_shape[1] - new_unpad[0], model_shape[0] - new_unpad[1]  # wh padding
    # pad=[dw/2,dh/2]
    bboxs[:, 0:4:2] = (bboxs[:, 0:4:2] * frame_shape[1]) / model_shape[1]
    bboxs[:, 1:4:2] = (bboxs[:, 1:4:2] * frame_shape[0]) / model_shape[0]
    # for i in range(2):
    #     bboxs[:,i:4:2]=(bboxs[:,i:4:2]-pad[i])/r
    return bboxs


def detect_postprocess(
    prediction, pad_img_shape, frame_shape, conf_thres=0.25, iou_thres=0.45
):
    # print(prediction[..., 4:].shape)
    valid_condidates = prediction[np.max(prediction[..., 4:], axis=1) > conf_thres]
    valid_condidates[:, :4] = xywh2xyxy(valid_condidates[:, :4])
    valid_condidates = valid_condidates[
        (valid_condidates[:, 0] > 0)
        & (valid_condidates[:, 1] > 0)
        & (valid_condidates[:, 2] > 0)
        & (valid_condidates[:, 3] > 0)
    ]
    valid_condidates = NMS(valid_condidates, iou_thres, conf_thres)
    valid_condidates = point_reback(valid_condidates, pad_img_shape, frame_shape)
    return valid_condidates
def rotate_image(image, angle):
    """
    绕图像中心旋转指定角度，并自动调整画布大小以避免裁剪
    """
    h, w = image.shape[:2]
    center = (w // 2, h // 2)

    # 获取旋转矩阵（不调整画布）
    M = cv2.getRotationMatrix2D(center, angle, 1.0)

    # 计算旋转后的新边界（防止裁剪）
    cos = abs(M[0, 0])
    sin = abs(M[0, 1])
    new_w = int((h * sin) + (w * cos))
    new_h = int((h * cos) + (w * sin))

    # 调整旋转矩阵的平移部分，使图像居中
    M[0, 2] += (new_w / 2) - center[0]
    M[1, 2] += (new_h / 2) - center[1]

    # 执行旋转
    rotated = cv2.warpAffine(
        image, M, (new_w, new_h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
    return rotated



if __name__ == "__main__":
    yolo = Model()
    # cap = cv2.VideoCapture(0)
    image = cv2.imread("yolo/datasets/images/train/1.png")
    pred = yolo.getPred(image, conf=0.2, iou=0.5)
    imgs = yolo.cutImg(image, pred)
    cv2.imshow("awa", imgs[0])
    cv2.imshow("awa2", imgs[1])
    cv2.waitKey(0)
    # img = yolo.draw(image, pred)

    # if img is not None:
    # scale = 0.3
    #     height, width = img.shape[:2]
    #     new_width = int(width * scale)
    #     new_height = int(height * scale)
    #
    #     # 缩放图像
    #     resized_img = cv2.resize(
    #         img, (new_width, new_height), interpolation=cv2.INTER_AREA
    #     )
    #     cv2.imshow("awa", resized_img)
    #     cv2.waitKey(0)
