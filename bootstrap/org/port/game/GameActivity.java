package org.port.game;

import android.app.NativeActivity;
import android.app.AlertDialog;
import java.io.*;
import java.nio.charset.StandardCharsets;

/** Called by the shared native pause overlay. Vulkan is initialized once per game process. */
public class GameActivity extends NativeActivity {
    public void openPortDriverMenu() {
        runOnUiThread(() -> {
            String driver="";
            try(BufferedReader r=new BufferedReader(new InputStreamReader(getAssets().open("port-meta.txt"),StandardCharsets.UTF_8))) {
                r.readLine(); r.readLine(); String s=r.readLine(); if(s!=null) driver=s;
            } catch(IOException e) {}
            final String[] labels=driver.isEmpty()?new String[]{"Системный Vulkan"}:new String[]{"Системный Vulkan",driver};
            new AlertDialog.Builder(this).setTitle("Vulkan — после перезапуска")
                .setItems(labels,(d,which)->{
                    getSharedPreferences("port-game",0).edit().putString("driver",which==0?"system":"bundled").apply();
                    new AlertDialog.Builder(this).setMessage("Выбранный драйвер будет использован при следующем запуске игры.")
                        .setPositiveButton("OK",null).show();
                }).setNegativeButton("Отмена",null).show();
        });
    }
}
