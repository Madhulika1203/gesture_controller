# Imports
import cv2
import mediapipe as mp
import pyautogui
import math
from enum import IntEnum
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from google.protobuf.json_format import MessageToDict
import screen_brightness_control as sbcontrol

pyautogui.FAILSAFE = False
mp_drawing = mp.solutions.drawing_utils
mp_hands = mp.solutions.hands

# Gesture Encodings
class Gest(IntEnum):
    FIST = 0
    PINKY = 1
    RING = 2
    MID = 4
    LAST3 = 7
    INDEX = 8
    FIRST2 = 12
    LAST4 = 15
    THUMB = 16
    PALM = 31
    V_GEST = 33
    TWO_FINGER_CLOSED = 34
    PINCH_MAJOR = 35
    PINCH_MINOR = 36

# Multi-handedness Labels
class HLabel(IntEnum):
    MINOR = 0
    MAJOR = 1

# Gesture Recognition
class HandRecog:
    def __init__(self, hand_label):
        self.finger = 0
        self.ori_gesture = Gest.PALM
        self.prev_gesture = Gest.PALM
        self.frame_count = 0
        self.hand_result = None
        self.hand_label = hand_label
    
    def update_hand_result(self, hand_result):
        self.hand_result = hand_result

    def get_signed_dist(self, point):
        if self.hand_result is None:
            return 0

        sign = -1
        if self.hand_result.landmark[point[0]].y < self.hand_result.landmark[point[1]].y:
            sign = 1
        dist = (self.hand_result.landmark[point[0]].x - self.hand_result.landmark[point[1]].x)**2
        dist += (self.hand_result.landmark[point[0]].y - self.hand_result.landmark[point[1]].y)**2
        dist = math.sqrt(dist)
        return dist * sign
    
    def get_dist(self, point):
        if self.hand_result is None: return 0
        dist = (self.hand_result.landmark[point[0]].x - self.hand_result.landmark[point[1]].x)**2
        dist += (self.hand_result.landmark[point[0]].y - self.hand_result.landmark[point[1]].y)**2
        return math.sqrt(dist)
    
    def get_dz(self, point):
        if self.hand_result is None: return 0
        return abs(self.hand_result.landmark[point[0]].z - self.hand_result.landmark[point[1]].z)

    # Finger State
    def set_finger_state(self):
        if self.hand_result is None:
            return

        points = [[8,5,0],[12,9,0],[16,13,0],[20,17,0]]
        self.finger = 0
        for idx, point in enumerate(points):
            dist = self.get_signed_dist(point[:2])
            dist2 = self.get_signed_dist(point[1:])
            try:
                ratio = round(dist/dist2,1)
            except:
                ratio = round(dist/0.01,1)

            self.finger = self.finger << 1
            if ratio > 0.5:
                self.finger = self.finger | 1
    
    # Gesture Classification
    def get_gesture(self):
        if self.hand_result is None:
            return Gest.PALM

        current_gesture = Gest.PALM
        
        # Pinch detection
        if self.finger in [Gest.LAST3, Gest.LAST4] and self.get_dist([8,4]) < 0.05:
            if self.hand_label == HLabel.MINOR:
                current_gesture = Gest.PINCH_MINOR
            else:
                current_gesture = Gest.PINCH_MAJOR

        elif self.finger == Gest.FIRST2:
            point = [[8,12],[5,9]]
            dist1 = self.get_dist(point[0])
            dist2 = self.get_dist(point[1])
            
            ratio = dist1 / dist2 if dist2 != 0 else 999
            if ratio > 1.7:
                current_gesture = Gest.V_GEST
            else:
                if self.get_dz([8,12]) < 0.1:
                    current_gesture = Gest.TWO_FINGER_CLOSED
                else:
                    current_gesture = Gest.MID
        
        else:
            current_gesture = self.finger

        # Noise Removal
        if current_gesture == self.prev_gesture:
            self.frame_count += 1
        else:
            self.frame_count = 0

        self.prev_gesture = current_gesture

        if self.frame_count > 4:
            self.ori_gesture = current_gesture

        return self.ori_gesture


# Controller Class
class Controller:
    tx_old = 0
    ty_old = 0
    trial = True
    flag = False
    grabflag = False
    pinchmajorflag = False
    pinchminorflag = False
    pinchstartxcoord = None
    pinchstartycoord = None
    pinchdirectionflag = None
    prevpinchlv = 0
    pinchlv = 0
    framecount = 0
    prev_hand = None
    pinch_threshold = 0.3
    
    def getpinchylv(self, hand_result):
        return round((self.pinchstartycoord - hand_result.landmark[8].y)*10,1)

    def getpinchxlv(self, hand_result):
        return round((hand_result.landmark[8].x - self.pinchstartxcoord)*10,1)
    
    def changesystembrightness(self):
        currentBrightnessLv = sbcontrol.get_brightness()[0]/100.0
        currentBrightnessLv += self.pinchlv/50.0
        currentBrightnessLv = max(0,min(1,currentBrightnessLv))
        sbcontrol.fade_brightness(int(100*currentBrightnessLv))
    
    def changesystemvolume(self):
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume.iid, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        currentVolumeLv = volume.GetMasterVolumeLevelScalar()
        currentVolumeLv += self.pinchlv / 50.0
        currentVolumeLv = max(0,min(1,currentVolumeLv))
        volume.SetMasterVolumeLevelScalar(currentVolumeLv, None)
    
    def scrollVertical(self):
        pyautogui.scroll(120 if self.pinchlv > 0 else -120)
        
    def scrollHorizontal(self):
        pyautogui.keyDown('shift')
        pyautogui.keyDown('ctrl')
        pyautogui.scroll(-120 if self.pinchlv > 0 else 120)
        pyautogui.keyUp('ctrl')
        pyautogui.keyUp('shift')

    def get_position(self, hand_result):
        point = 9
        hx = hand_result.landmark[point].x
        hy = hand_result.landmark[point].y
        
        sx, sy = pyautogui.size()
        x_old, y_old = pyautogui.position()

        x = int(hx * sx)
        y = int(hy * sy)

        if self.prev_hand is None:
            self.prev_hand = (x,y)

        delta_x = x - self.prev_hand[0]
        delta_y = y - self.prev_hand[1]

        distsq = delta_x**2 + delta_y**2

        if distsq <= 25:
            ratio = 0
        elif distsq <= 900:
            ratio = 0.07 * math.sqrt(distsq)
        else:
            ratio = 2.1

        self.prev_hand = (x,y)

        return (x_old + delta_x*ratio, y_old + delta_y*ratio)

    def pinch_control_init(self, hand_result):
        self.pinchstartxcoord = hand_result.landmark[8].x
        self.pinchstartycoord = hand_result.landmark[8].y
        self.pinchlv = 0
        self.prevpinchlv = 0
        self.framecount = 0

    def pinch_control(self, hand_result, controlHorizontal, controlVertical):
        if self.framecount == 5:
            self.framecount = 0
            self.pinchlv = self.prevpinchlv

            if self.pinchdirectionflag == True:
                controlHorizontal()
            else:
                controlVertical()

        lvx = self.getpinchxlv(hand_result)
        lvy = self.getpinchylv(hand_result)
            
        if abs(lvy) > abs(lvx) and abs(lvy) > self.pinch_threshold:
            self.pinchdirectionflag = False
            if abs(self.prevpinchlv - lvy) < self.pinch_threshold:
                self.framecount += 1
            else:
                self.prevpinchlv = lvy
                self.framecount = 0

        elif abs(lvx) > self.pinch_threshold:
            self.pinchdirectionflag = True
            if abs(self.prevpinchlv - lvx) < self.pinch_threshold:
                self.framecount += 1
            else:
                self.prevpinchlv = lvx
                self.framecount = 0

    def handle_controls(self, gesture, hand_result):
        x,y = None,None

        if gesture != Gest.PALM:
            x,y = self.get_position(hand_result)

        if gesture != Gest.FIST and self.grabflag:
            self.grabflag = False
            pyautogui.mouseUp(button="left")

        if gesture != Gest.PINCH_MAJOR and self.pinchmajorflag:
            self.pinchmajorflag = False

        if gesture != Gest.PINCH_MINOR and self.pinchminorflag:
            self.pinchminorflag = False

        if gesture == Gest.V_GEST:
            self.flag = True
            pyautogui.moveTo(x,y,duration=0.1)

        elif gesture == Gest.FIST:
            if not self.grabflag:
                self.grabflag = True
                pyautogui.mouseDown(button="left")
            pyautogui.moveTo(x,y,duration=0.1)

        elif gesture == Gest.MID and self.flag:
            pyautogui.click()
            self.flag = False

        elif gesture == Gest.INDEX and self.flag:
            pyautogui.click(button='right')
            self.flag = False

        elif gesture == Gest.TWO_FINGER_CLOSED and self.flag:
            pyautogui.doubleClick()
            self.flag = False

        elif gesture == Gest.PINCH_MINOR:
            if not self.pinchminorflag:
                self.pinch_control_init(hand_result)
                self.pinchminorflag = True
            self.pinch_control(hand_result, self.scrollHorizontal, self.scrollVertical)

        elif gesture == Gest.PINCH_MAJOR:
            if not self.pinchmajorflag:
                self.pinch_control_init(hand_result)
                self.pinchmajorflag = True
            self.pinch_control(hand_result, self.changesystembrightness, self.changesystemvolume)


# MAIN CONTROLLER
class GestureController:
    gc_mode = 1
    cap = None
    CAM_HEIGHT = None
    CAM_WIDTH = None
    hr_major = None
    hr_minor = None
    dom_hand = True

    def __init__(self):
        GestureController.gc_mode = 1
        GestureController.cap = cv2.VideoCapture(0)
        GestureController.CAM_HEIGHT = GestureController.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        GestureController.CAM_WIDTH = GestureController.cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    
    @staticmethod
    def classify_hands(results):
        left, right = None, None
        try:
            handedness = MessageToDict(results.multi_handedness[0])
            if handedness['classification'][0]['label'] == 'Right':
                right = results.multi_hand_landmarks[0]
            else:
                left = results.multi_hand_landmarks[0]
        except: pass

        try:
            handedness = MessageToDict(results.multi_handedness[1])
            if handedness['classification'][0]['label'] == 'Right':
                right = results.multi_hand_landmarks[1]
            else:
                left = results.multi_hand_landmarks[1]
        except: pass

        if GestureController.dom_hand:
            GestureController.hr_major = right
            GestureController.hr_minor = left
        else:
            GestureController.hr_major = left
            GestureController.hr_minor = right

    def start(self):
        handmajor = HandRecog(HLabel.MAJOR)
        handminor = HandRecog(HLabel.MINOR)

        with mp_hands.Hands(max_num_hands=2,
                            min_detection_confidence=0.5,
                            min_tracking_confidence=0.5) as hands:

            while GestureController.cap.isOpened() and GestureController.gc_mode:
                success, image = GestureController.cap.read()
                if not success:
                    continue

                image = cv2.cvtColor(cv2.flip(image, 1), cv2.COLOR_BGR2RGB)
                image.flags.writeable = False
                results = hands.process(image)

                image.flags.writeable = True
                image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

                if results.multi_hand_landmarks:
                    GestureController.classify_hands(results)

                    handmajor.update_hand_result(GestureController.hr_major)
                    handminor.update_hand_result(GestureController.hr_minor)

                    handmajor.set_finger_state()
                    handminor.set_finger_state()

                    gest_name = handminor.get_gesture()

                    if gest_name == Gest.PINCH_MINOR:
                        Controller().handle_controls(gest_name, handminor.hand_result)
                    else:
                        gest_name = handmajor.get_gesture()
                        Controller().handle_controls(gest_name, handmajor.hand_result)

                    for hand_landmarks in results.multi_hand_landmarks:
                        mp_drawing.draw_landmarks(image, hand_landmarks, mp_hands.HAND_CONNECTIONS)

                else:
                    Controller.prev_hand = None

                cv2.imshow('Gesture Controller', image)
                if cv2.waitKey(5) & 0xFF == 13:
                    break

        GestureController.cap.release()
        cv2.destroyAllWindows()


# Run the app
gc1 = GestureController()
gc1.start()




