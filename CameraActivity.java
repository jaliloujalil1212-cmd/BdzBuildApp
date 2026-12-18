package com.system.update;

import android.app.Activity;
import android.content.Intent;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.os.Bundle;
import android.os.Environment;
import java.io.FileOutputStream;

public class CameraActivity extends Activity {
    private Camera camera;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Intent intent = getIntent();
        int camId = intent.getIntExtra("cam_id", 1);

        try {
            camera = Camera.open(camId);
            camera.setPreviewTexture(new SurfaceTexture(0));
            camera.startPreview();
            camera.takePicture(null, null, new Camera.PictureCallback() {
                @Override
                public void onPictureTaken(byte[] data, Camera cam) {
                    try {
                        String path = Environment.getExternalStorageDirectory() + "/cam.jpg";
                        FileOutputStream fos = new FileOutputStream(path);
                        fos.write(data); fos.close();
                        
                        Intent serviceIntent = new Intent(CameraActivity.this, MainService.class);
                        serviceIntent.setAction("SEND_CAMERA_PHOTO");
                        serviceIntent.putExtra("path", path);
                        startService(serviceIntent);
                    } catch (Exception e) {}
                    cam.stopPreview(); cam.release();
                    finish();
                }
            });
        } catch (Exception e) {
            finish();
        }
    }
}
