package org.port.game;

import android.app.NativeActivity;
import android.app.AlertDialog;
import android.content.Intent;
import android.widget.Toast;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public class GameActivity extends NativeActivity {
    private static final int PICK_DRIVER=4132;
    public void sharePortRuntimeLog() {
        runOnUiThread(() -> {
            File root=new File(getExternalFilesDir(null),"port-payload");
            File log=new File(root,"log.txt");
            try {
                if(!log.isFile()) { notice("Журнал запуска пока отсутствует."); return; }
                try(RandomAccessFile r=new RandomAccessFile(log,"r")) {
                    int n=(int)Math.min(r.length(),65536); byte[] bytes=new byte[n];
                    r.seek(r.length()-n); r.readFully(bytes);
                    android.content.ClipboardManager clipboard=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                    clipboard.setPrimaryClip(android.content.ClipData.newPlainText("PORT log",new String(bytes,StandardCharsets.UTF_8)));
                }
                notice("Последние 64 КБ журнала запуска скопированы. Вставьте их в сообщение.");
            } catch(Exception e) { notice(e.getMessage()); }
        });
    }
    private String bundledDriver() {
        try(BufferedReader r=new BufferedReader(new InputStreamReader(getAssets().open("port-meta.txt"),StandardCharsets.UTF_8))) {
            r.readLine(); r.readLine(); String s=r.readLine(); return s==null?"":s;
        } catch(IOException e) { return ""; }
    }
    private void notice(String message) {
        if(!isFinishing()) new AlertDialog.Builder(this).setMessage(message).setPositiveButton("OK",null).show();
    }
    public void openPortDriverMenu() {
        runOnUiThread(() -> {
            String choice="bundled";
            try { choice=DriverZip.selected(this); } catch(IOException ignored) {}
            final String bundled=bundledDriver();
            ArrayList<String> labels=new ArrayList<>(), values=new ArrayList<>();
            labels.add("Системный Vulkan"); values.add("system");
            if(!bundled.isEmpty()) { labels.add("Встроенный: "+bundled); values.add("bundled"); }
            String imported=choice.startsWith("import:")?choice:"";
            if(imported.isEmpty()) try { imported=DriverZip.lastImported(this); } catch(IOException ignored) {}
            if(!imported.isEmpty()&&!DriverZip.resolve(this,imported,bundled).isEmpty()) {
                labels.add("Импортированный: "+DriverZip.label(imported)); values.add(imported);
            }
            labels.add("Импорт драйвера из ZIP…"); values.add("import");
            labels.add("Скопировать журнал запуска"); values.add("log");
            new AlertDialog.Builder(this).setTitle("Vulkan — после перезапуска")
                .setSingleChoiceItems(labels.toArray(new String[0]),Math.max(0,values.indexOf(choice)),(d,which)->{
                    d.dismiss();
                    String value=values.get(which);
                    if("log".equals(value)) { sharePortRuntimeLog(); }
                    else if("import".equals(value)) {
                        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);
                        i.setType("*/*"); i.addCategory(Intent.CATEGORY_OPENABLE);
                        try { startActivityForResult(i,PICK_DRIVER); } catch(Exception e) { notice(e.getMessage()); }
                    } else {
                        try { DriverZip.select(this,value); notice("Драйвер применяется при следующем запуске игры."); }
                        catch(IOException e) { notice(e.getMessage()); }
                    }
                }).setNegativeButton("Отмена",null).show();
        });
    }
    @Override protected void onActivityResult(int request,int result,Intent data) {
        super.onActivityResult(request,result,data);
        if(request!=PICK_DRIVER||result!=RESULT_OK||data==null||data.getData()==null) return;
        final android.net.Uri uri=data.getData();
        new AlertDialog.Builder(this).setTitle("Импорт Vulkan")
            .setMessage("Драйвер содержит исполняемый код. Устанавливайте ZIP только из доверенного источника.")
            .setNegativeButton("Отмена",null).setPositiveButton("Импорт",(d,w)->{
                Toast.makeText(this,"Импорт драйвера…",Toast.LENGTH_SHORT).show();
                new Thread(()->{
                    try {
                        String lib=DriverZip.install(this,uri);
                        runOnUiThread(()->notice(lib+" — применяется после полного перезапуска игры."));
                    } catch(Exception e) { runOnUiThread(()->notice("Ошибка импорта: "+e.getMessage())); }
                },"port-driver-import").start();
            }).show();
    }
}
