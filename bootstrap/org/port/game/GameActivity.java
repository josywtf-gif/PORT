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
    private void copyGraphicsDiagnostics() {
        new Thread(() -> {
            try {
                File log=new File(getExternalFilesDir(null),"port-payload/log.txt");
                if(!log.isFile()) { runOnUiThread(()->notice("Журнал запуска пока отсутствует.")); return; }
                ArrayList<String> initial=new ArrayList<>();
                ArrayDeque<String> recent=new ArrayDeque<>();
                int found=0;
                try(BufferedReader r=new BufferedReader(new InputStreamReader(new FileInputStream(log),StandardCharsets.UTF_8))) {
                    String line;
                    while((line=r.readLine())!=null) {
                        String lower=line.toLowerCase(Locale.ROOT);
                        boolean important=lower.contains("[red]")||lower.contains("shader bundle")||
                            lower.contains("compute warm-up")||lower.contains("compute pipelines made ahead")||
                            lower.contains("compute dispatch pipeline ready")||lower.contains("compute pipeline failed")||
                            lower.contains("missing shader")||lower.contains("no program")||
                            lower.contains("pipeline cache")||lower.contains("[vk] gpu ")||
                            lower.contains("[vk] driver ")||lower.contains("swapchain")||lower.contains("env.txt:")||
                            lower.contains("vulkan driver")||lower.contains("crash")||lower.contains("device lost");
                        if(!important) continue;
                        found++;
                        if(line.length()>600) line=line.substring(0,600);
                        if(initial.size()<12) initial.add(line);
                        else { if(recent.size()>=26) recent.removeFirst(); recent.addLast(line); }
                    }
                }
                String report="PORT — диагностика графики ("+found+" строк)\n"+String.join("\n",initial)+
                    "\n--- последние сообщения ---\n"+String.join("\n",recent);
                runOnUiThread(()->{
                    android.content.ClipboardManager clipboard=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                    clipboard.setPrimaryClip(android.content.ClipData.newPlainText("PORT graphics diagnostics",report));
                    notice("Диагностика графики скопирована. Вставьте её в сообщение.");
                });
            } catch(Exception e) { runOnUiThread(()->notice(e.getMessage())); }
        },"port-graphics-log").start();
    }
    private File payload() { return new File(getExternalFilesDir(null),"port-payload"); }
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
            labels.add("Скопировать диагностику графики"); values.add("graphics");
            labels.add("Скопировать журнал запуска"); values.add("log");
            new AlertDialog.Builder(this).setTitle("Vulkan — после перезапуска")
                .setSingleChoiceItems(labels.toArray(new String[0]),Math.max(0,values.indexOf(choice)),(d,which)->{
                    d.dismiss();
                    String value=values.get(which);
                    if("graphics".equals(value)) { copyGraphicsDiagnostics(); }
                    else if("log".equals(value)) { sharePortRuntimeLog(); }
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
        if(result!=RESULT_OK||data==null||data.getData()==null) return;
        if(request!=PICK_DRIVER) return;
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
