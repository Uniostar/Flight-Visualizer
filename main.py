import sys
import os
import pandas as pd
import numpy as np

from PyQt5.QtWidgets import (QApplication, QWidget, QLabel, QSlider, QPushButton,
                              QGridLayout, QFileDialog, QMessageBox)
from PyQt5.QtGui import QPixmap
from PyQt5.QtCore import Qt, QTimer

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import trimesh

FPS = 60
ORIENTATION_THRESHOLD = 0.5

# These are set in __main__ before Dashboard is instantiated
df = None
frame_count = 0
faces = None
centered_vertices = None


def rotation_matrix(roll, pitch, yaw):
    r, p, y = np.deg2rad(roll), np.deg2rad(pitch), np.deg2rad(yaw)
    Rx = np.array([[1,0,0],[0,np.cos(r),-np.sin(r)],[0,np.sin(r),np.cos(r)]])
    Ry = np.array([[np.cos(p),0,np.sin(p)],[0,1,0],[-np.sin(p),0,np.cos(p)]])
    Rz = np.array([[np.cos(y),-np.sin(y),0],[np.sin(y),np.cos(y),0],[0,0,1]])
    return Rz @ Ry @ Rx


class Dashboard(QWidget):
    def __init__(self, images):
        super().__init__()
        self.setWindowTitle("Video + Telemetry Dashboard")
        self.images = images
        self.current_frame = 0
        self.is_playing = False
        self.last_roll = None
        self.last_pitch = None
        self.last_yaw = None
        self.poly_collection = None

        layout = QGridLayout()
        self.setLayout(layout)

        self.video_label = QLabel()
        self.video_label.setScaledContents(True)
        layout.addWidget(self.video_label, 0, 0, 1, 4)

        self.temp_label  = QLabel("Temp: ");     layout.addWidget(self.temp_label,  1, 0)
        self.pres_label  = QLabel("Pressure: "); layout.addWidget(self.pres_label,  1, 1)
        self.alt_label   = QLabel("Altitude: "); layout.addWidget(self.alt_label,   1, 2)
        self.hum_label   = QLabel("Humidity: "); layout.addWidget(self.hum_label,   1, 3)
        self.roll_label  = QLabel("Roll: ");     layout.addWidget(self.roll_label,  2, 0)
        self.pitch_label = QLabel("Pitch: ");    layout.addWidget(self.pitch_label, 2, 1)
        self.yaw_label   = QLabel("Yaw: ");      layout.addWidget(self.yaw_label,   2, 2)

        self.fig = Figure(figsize=(5, 5))
        self.fig.patch.set_facecolor('none')
        self.ax = self.fig.add_subplot(111, projection='3d')
        self.ax.set_xlim([-1, 1]); self.ax.set_ylim([-1, 1]); self.ax.set_zlim([-1, 1])
        self.ax.set_xlabel("X"); self.ax.set_ylabel("Y"); self.ax.set_zlabel("Z")
        self.ax.view_init(elev=20, azim=30)
        self.canvas = FigureCanvas(self.fig)
        layout.addWidget(self.canvas, 0, 4, 3, 1)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimum(0)
        self.slider.setMaximum(frame_count - 1)
        layout.addWidget(self.slider, 3, 0, 1, 5)
        self.slider.valueChanged.connect(self.slider_changed)

        self.play_button = QPushButton("Play")
        layout.addWidget(self.play_button, 4, 0, 1, 5)
        self.play_button.clicked.connect(self.toggle_play)

        self.video_timer = QTimer()
        self.video_timer.timeout.connect(self.next_frame)

        self.show_frame(0)

    def orientation_changed(self, pitch, roll, yaw):
        if self.last_roll is None:
            return True
        return (abs(roll  - self.last_roll)  > ORIENTATION_THRESHOLD or
                abs(pitch - self.last_pitch) > ORIENTATION_THRESHOLD or
                abs(yaw   - self.last_yaw)   > ORIENTATION_THRESHOLD)

    def draw_model(self, idx):
        csv_idx = min(idx + 1, frame_count - 1)
        row = df.iloc[csv_idx]

        pitch = row['pitch_deg']
        roll  = row['roll_deg'] + 90
        yaw   = row['yaw_deg']

        if not self.orientation_changed(pitch, roll, yaw):
            return

        self.last_roll  = pitch
        self.last_pitch = roll
        self.last_yaw   = yaw

        R = rotation_matrix(roll, pitch, yaw)
        rotated_vertices = (R @ centered_vertices.T).T
        mesh_triangles = [rotated_vertices[face] for face in faces]

        if self.poly_collection is not None:
            self.poly_collection.remove()

        self.poly_collection = Poly3DCollection(
            mesh_triangles,
            facecolors='skyblue',
            linewidths=0.2,
            edgecolors='k',
            alpha=0.9
        )

        self.ax.set_xlim([-1, 1]); self.ax.set_ylim([-1, 1]); self.ax.set_zlim([-1, 1])
        self.ax.add_collection3d(self.poly_collection)
        self.canvas.draw_idle()

    def show_frame(self, idx):
        idx = max(0, min(frame_count - 1, idx))
        self.current_frame = idx

        self.slider.blockSignals(True)
        self.slider.setValue(idx)
        self.slider.blockSignals(False)

        self.video_label.setPixmap(self.images[idx])

        csv_idx = min(idx + 1, frame_count - 1)
        row = df.iloc[csv_idx]

        self.temp_label.setText(f"Temp: {row['temperature_C']:.2f} °C")
        self.pres_label.setText(f"Pressure: {row['pressure_hPa']:.2f} hPa")
        self.alt_label.setText(f"Altitude: {row['alt_ft']:.2f} ft")
        self.hum_label.setText(f"Humidity: {row['humidity_%']:.2f} %")
        self.roll_label.setText(f"Roll: {row['pitch_deg']:.2f} deg")
        self.pitch_label.setText(f"Pitch: {row['roll_deg']:.2f} deg")
        self.yaw_label.setText(f"Yaw: {row['yaw_deg']:.2f} deg")

        self.draw_model(idx)

    def slider_changed(self, val):
        self.show_frame(int(val))

    def toggle_play(self):
        if self.is_playing:
            self.is_playing = False
            self.play_button.setText("Play")
            self.video_timer.stop()
        else:
            self.is_playing = True
            self.play_button.setText("Pause")
            self.video_timer.start(int(1000 / FPS))

    def next_frame(self):
        self.current_frame += 1
        if self.current_frame >= frame_count:
            self.current_frame = 0
        self.show_frame(self.current_frame)


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Ask the user to pick their session folder
    folder = QFileDialog.getExistingDirectory(
        None,
        "Select Session Folder (must contain data.csv and JPG images)",
        os.path.expanduser("~")
    )
    if not folder:
        sys.exit(0)

    # Validate required files
    csv_path = os.path.join(folder, "data.csv")
    if not os.path.exists(csv_path):
        QMessageBox.critical(
            None, "Missing File",
            f"Could not find data.csv in the selected folder.\n\n"
            f"Selected: {folder}\n\n"
            "Please select a folder that contains data.csv and the JPG image frames."
        )
        sys.exit(1)

    image_files = sorted([f for f in os.listdir(folder) if f.lower().endswith(".jpg")])
    if not image_files:
        QMessageBox.critical(
            None, "Missing Files",
            f"No .jpg image files found in:\n{folder}\n\n"
            "Please select a folder that contains the JPG image frames."
        )
        sys.exit(1)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    model_file = os.path.join(script_dir, "model.obj")
    if not os.path.exists(model_file):
        QMessageBox.critical(
            None, "Missing File",
            f"model.obj not found at:\n{model_file}\n\n"
            "Please make sure model.obj is in the same folder as main.py."
        )
        sys.exit(1)

    # Load data into globals so Dashboard can access them
    df = pd.read_csv(csv_path)
    frame_count = len(df)

    mesh = trimesh.load(model_file, process=True)
    vertices = np.array(mesh.vertices)
    faces = np.array(mesh.faces)
    centered_vertices = vertices - vertices.mean(axis=0)
    centered_vertices *= 0.3

    images = [QPixmap(os.path.join(folder, f)) for f in image_files]

    dashboard = Dashboard(images)
    dashboard.show()
    sys.exit(app.exec_())
