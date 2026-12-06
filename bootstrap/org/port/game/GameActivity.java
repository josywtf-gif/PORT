package org.port.game;

import android.app.NativeActivity;
import android.app.AlertDialog;
import android.content.Intent;
import android.widget.Toast;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public class GameActivity extends NativeActivity {
    private static final int PICK_DRIVER=4132, SAVE_DIAGNOSTICS=4133;
    private final java.util.concurrent.atomic.AtomicBoolean reportBusy=new java.util.concurrent.atomic.AtomicBoolean();
    private static RandomAccessFile processLock;
    private static java.nio.channels.FileLock heldLock;

    @Override public void onCreate(android.os.Bundle state) {
        try {
            if(heldLock==null) {
                processLock=new RandomAccessFile(new File(getFilesDir(),"port-game.lock"),"rw");
                heldLock=processLock.getChannel().tryLock();
                if(heldLock==null) throw new IOException("Game process already running");
            }
        } catch(IOException e) { throw new IllegalStateException(e); }
        super.onCreate(state);
        if(getIntent().getBooleanExtra("port.warm",false)) showShaderPreparation();
        else if(getIntent().getBooleanExtra("port.warm.interrupted",false)) {
            new AlertDialog.Builder(this).setTitle("Предыдущая подготовка Vulkan не завершилась")
                .setMessage("Автоматический прогрев пропущен, чтобы избежать повторного сбоя драйвера. Можно продолжить игру, повторить подготовку или выбрать системный драйвер.")
                .setPositiveButton("Системный",(d,w)->confirmDriver("system"))
                .setNeutralButton("Повторить",(d,w)->{
                    try { confirmDriver(DriverZip.selected(this)); } catch(IOException e) { notice(e.getMessage()); }
                }).setNegativeButton("Продолжить",null).show();
        }
    }
    private void restartForDriver() {
        Intent i=new Intent(this,Bootstrap.class);
        i.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
        i.putExtra("port.force.warm",true);
        startActivity(i);
        finish();
    }
    private void confirmDriver(String value) {
        new AlertDialog.Builder(this).setTitle("Смена Vulkan-драйвера")
            .setMessage("Игра автоматически перезапустится. Старый кеш драйвера будет очищен, известные пайплайны собраны заново. Сохраните игровой прогресс перед подтверждением.")
            .setNegativeButton("Отмена",null).setPositiveButton("Применить",(d,w)->{
                try { DriverZip.select(this,value); restartForDriver(); }
                catch(IOException e) { notice(e.getMessage()); }
            }).show();
    }
    private void showShaderPreparation() {
        final android.app.Dialog dialog=new android.app.Dialog(this);
        android.widget.LinearLayout content=new android.widget.LinearLayout(this);
        content.setOrientation(1); content.setGravity(android.view.Gravity.CENTER);
        int pad=(int)(24*getResources().getDisplayMetrics().density); content.setPadding(pad,pad,pad,pad);
        content.setBackgroundColor(0xff14211d);
        android.widget.TextView label=new android.widget.TextView(this);
        label.setTextColor(0xffe6f4ec); label.setTextSize(17); label.setGravity(android.view.Gravity.CENTER);
        label.setText("Подготовка шейдеров Vulkan…");
        content.addView(label,new android.widget.LinearLayout.LayoutParams(-1,-2));
        android.widget.ProgressBar progress=new android.widget.ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        progress.setIndeterminate(true);
        progress.setProgressTintList(android.content.res.ColorStateList.valueOf(0xff6ed8a3));
        content.addView(progress,new android.widget.LinearLayout.LayoutParams(-1,pad));
        dialog.setContentView(content); dialog.setCancelable(false);
        dialog.show();
        if(dialog.getWindow()!=null) dialog.getWindow().setLayout(Math.min(getResources().getDisplayMetrics().widthPixels-pad*2, pad*20),-2);
        final android.os.Handler handler=new android.os.Handler(android.os.Looper.getMainLooper());
        final long started=android.os.SystemClock.elapsedRealtime();
        final File root=payload();
        handler.post(new Runnable() {
            @Override public void run() {
                if(isFinishing()||isDestroyed()) { dialog.dismiss(); return; }
                try {
                    File f=new File(root,"port-warm-status");
                    if(f.isFile()&&f.length()<1024) {
                        String[] s=new String(java.nio.file.Files.readAllBytes(f.toPath()),StandardCharsets.UTF_8).trim().split(" ");
                        if(s.length==4) {
                            int done=Integer.parseInt(s[1]),total=Integer.parseInt(s[2]),bad=Integer.parseInt(s[3]);
                            if("done".equals(s[0])) {
                                File target=new File(root,"port-warm-target");
                                java.nio.file.Files.copy(target.toPath(),new File(root,"port-warm-done.part").toPath(),java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                                java.nio.file.Files.move(new File(root,"port-warm-done.part").toPath(),new File(root,"port-warm-done").toPath(),java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                                dialog.dismiss(); return;
                            }
                            if("error".equals(s[0])) {
                                dialog.dismiss();
                                new AlertDialog.Builder(GameActivity.this).setTitle("Подготовка Vulkan завершилась с ошибками")
                                    .setMessage("Ошибок: "+bad+". Подробности в журнале. Можно попробовать системный драйвер или продолжить без гарантии корректной графики.")
                                    .setPositiveButton("Системный драйвер",(d,w)->confirmDriver("system"))
                                    .setNegativeButton("Продолжить",null).show(); return;
                            }
                            String phase="scan".equals(s[0])?"Проверка SPIR-V":"graphics".equals(s[0])?"Графические пайплайны":"compute".equals(s[0])?"Вычислительные пайплайны":"Подготовка Vulkan";
                            label.setText(phase+"\n"+done+" / "+total+(bad>0?" · ошибок: "+bad:""));
                            progress.setIndeterminate(total<=0);
                            if(total>0) { progress.setMax(total); progress.setProgress(Math.min(done,total)); }
                        }
                    }
                } catch(Exception ignored) {}
                if(android.os.SystemClock.elapsedRealtime()-started>300000) {
                    dialog.dismiss(); notice("Подготовка не подтвердила завершение. Проверьте журнал или перезапустите игру."); return;
                }
                handler.postDelayed(this,250);
            }
        });
    }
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
    private void saveDiagnostics() {
        Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT);
        i.setType("application/zip"); i.addCategory(Intent.CATEGORY_OPENABLE);
        i.putExtra(Intent.EXTRA_TITLE,"PORT-runtime-"+getPackageName()+"-"+System.currentTimeMillis()+".zip");
        try { startActivityForResult(i,SAVE_DIAGNOSTICS); } catch(Exception e) { notice(e.getMessage()); }
    }
    private static void writeReportFile(java.util.zip.ZipOutputStream zip, File root, String name, long limit,
                                        StringBuilder manifest) throws IOException {
        File f=new File(root,name);
        if(!f.isFile() || !f.getCanonicalFile().equals(f.getAbsoluteFile())) {
            manifest.append(name).append(": absent or not a regular local file\n"); return;
        }
        try(RandomAccessFile in=new RandomAccessFile(f,"r")) {
            long length=in.length(), count=Math.min(length,limit);
            // Snapshot the initial length; do not chase a log that is growing during the export.
            zip.putNextEntry(new java.util.zip.ZipEntry(name));
            byte[] buf=new byte[65536]; long remain=count;
            while(remain>0) {
                int n=in.read(buf,0,(int)Math.min(remain,buf.length));
                if(n<0) break;
                zip.write(buf,0,n); remain-=n;
            }
            zip.closeEntry();
            manifest.append(name).append(": ").append(count-remain).append("/").append(length).append(" bytes");
            if(remain!=0 || length>limit) manifest.append(" (partial)");
            manifest.append("\n");
        }
    }
    private void exportDiagnostics(android.net.Uri uri) {
        if(!reportBusy.compareAndSet(false,true)) { notice("Отчёт уже сохраняется"); return; }
        Toast.makeText(this,"Сохранение диагностики…",Toast.LENGTH_SHORT).show();
        new Thread(()->{
            File temp=null;
            try {
                File root=payload();
                temp=File.createTempFile("runtime-report-", ".zip", getCacheDir());
                try(java.util.zip.ZipOutputStream zip=new java.util.zip.ZipOutputStream(new BufferedOutputStream(new FileOutputStream(temp)))) {
                    StringBuilder m=new StringBuilder("PORT runtime diagnostics schema 1\n");
                    m.append("package=").append(getPackageName()).append("\nAndroid API=").append(android.os.Build.VERSION.SDK_INT)
                        .append("\nmodel=").append(android.os.Build.MODEL).append("\n");
                    m.append("graphics_mode=").append(graphicsMode()).append("\n");
                    try { m.append("driver_selection=").append(DriverZip.selected(this)).append("\n"); } catch(IOException ignored) {}
                    android.app.ActivityManager am=(android.app.ActivityManager)getSystemService(ACTIVITY_SERVICE);
                    android.app.ActivityManager.MemoryInfo mem=new android.app.ActivityManager.MemoryInfo(); am.getMemoryInfo(mem);
                    m.append("ram_total=").append(mem.totalMem).append("\nram_available=").append(mem.availMem).append("\n");
                    m.append("shader_bundle_bytes=").append(new File(root,"shaders.dmsv").length()).append("\n");
                    m.append("pipeline_cache_bytes=").append(new File(root,"vk_pipeline_cache.bin").length()).append("\n");
                    // Full runtime log, streamed; only a safety ceiling for abnormally large logs.
                    writeReportFile(zip,root,"log.txt",128L*1024*1024,m);
                    writeReportFile(zip,root,"port-warm-status",4096,m);
                    writeReportFile(zip,root,"port-readiness.json",8L*1024*1024,m);
                    // Bounded movie evidence created only by the affected legacy title's runtime.
                    writeReportFile(zip,root,"port-movie-frame-0.ppm",3L*1024*1024,m);
                    writeReportFile(zip,root,"port-movie-frame-1.ppm",3L*1024*1024,m);
                    writeReportFile(zip,root,"port-movie-aac-s16le.pcm",192000L,m);
                    writeReportFile(zip,root,"port-movie-mix-s16le.pcm",192000L,m);
                    // Recipes are portable pipeline state, not the driver-specific binary cache.
                    writeReportFile(zip,root,"vk_pipelines.bin",16L*1024*1024,m);
                    writeReportFile(zip,root,"vk_compute_pipes.bin",4L*1024*1024,m);
                    // Collect the actual conflict tables, not only their row count.
                    File[] profiles=new File(root,"profile").listFiles();
                    int tables=0;
                    if(profiles!=null) {
                        Arrays.sort(profiles,Comparator.comparing(File::getName));
                        for(File profile:profiles) {
                            if(!profile.getName().matches("[0-9a-fA-F]{16}") || !profile.isDirectory()) continue;
                            String name="profile/"+profile.getName()+"/shader_map.tsv.conflicts.tsv";
                            if(!new File(root,name).isFile()) continue;
                            if(tables++>=16) { m.append("conflict tables: export limit reached\n"); break; }
                            writeReportFile(zip,root,name,2L*1024*1024,m);
                        }
                    }
                    zip.putNextEntry(new java.util.zip.ZipEntry("summary.txt"));
                    zip.write(m.toString().getBytes(StandardCharsets.UTF_8)); zip.closeEntry();
                }
                try(OutputStream out=getContentResolver().openOutputStream(uri,"wt")) {
                    if(out==null) throw new IOException("Не удалось открыть выбранный файл");
                    try(InputStream in=new BufferedInputStream(new FileInputStream(temp))) {
                        byte[] b=new byte[65536]; int n; while((n=in.read(b))!=-1) out.write(b,0,n);
                    }
                }
                runOnUiThread(()->notice("Диагностический ZIP сохранён. Перед отправкой можно проверить содержимое журнала."));
            } catch(Exception e) { runOnUiThread(()->notice("Ошибка сохранения ZIP: "+e.getMessage())); }
            finally { if(temp!=null) temp.delete(); reportBusy.set(false); }
        },"port-runtime-report").start();
    }
    private int graphicsMode() {
        try(InputStream in=new FileInputStream(new File(payload(),"port-graphics-mode"))) {
            int c=in.read(); return c>='1'&&c<='3'?c-'0':0;
        } catch(IOException ignored) { return 0; }
    }
    private void openGraphicsModes() {
        String[] labels={"Обычный режим","Синхронная компиляция pipeline","Без переиспользования графического состояния","Оба режима совместимости"};
        new AlertDialog.Builder(this).setTitle("Диагностика изображения")
            .setSingleChoiceItems(labels,graphicsMode(),(d,which)->{
                d.dismiss();
                new AlertDialog.Builder(this).setTitle(labels[which])
                    .setMessage("Игра перезапустится без смены драйвера. Режимы совместимости могут снизить FPS; они нужны для проверки артефактов, теней, текстур и отсутствующих объектов. Сохраните игровой прогресс.")
                    .setNegativeButton("Отмена",null).setPositiveButton("Применить",(dd,w)->{
                        try {
                            File target=new File(payload(),"port-graphics-mode"), tmp=new File(payload(),"port-graphics-mode.part");
                            java.nio.file.Files.write(tmp.toPath(),Integer.toString(which).getBytes(StandardCharsets.UTF_8));
                            java.nio.file.Files.move(tmp.toPath(),target.toPath(),java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                            Intent i=new Intent(this,Bootstrap.class); i.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
                            startActivity(i); finish();
                        } catch(Exception e) { notice(e.getMessage()); }
                    }).show();
            }).setNegativeButton("Отмена",null).show();
    }
    private void copyDiagnostics(boolean audio) {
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
                            lower.contains("vulkan driver")||lower.contains("crash")||lower.contains("device lost")||lower.contains("port draw_")||
                            lower.contains("port dummy_texture")||lower.contains("port graphics mode");
                        if(audio) important=lower.contains("port audio")||lower.contains("audio #")||lower.contains("aaudio")||lower.contains("audioout")||lower.contains("underrun")||lower.contains("audren");
                        if(!important) continue;
                        found++;
                        if(line.length()>600) line=line.substring(0,600);
                        if(initial.size()<12) initial.add(line);
                        else { if(recent.size()>=26) recent.removeFirst(); recent.addLast(line); }
                    }
                }
                String report="PORT — диагностика "+(audio?"звука":"графики")+" ("+found+" строк)\n"+String.join("\n",initial)+
                    "\n--- последние сообщения ---\n"+String.join("\n",recent);
                runOnUiThread(()->{
                    android.content.ClipboardManager clipboard=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                    clipboard.setPrimaryClip(android.content.ClipData.newPlainText(audio?"PORT audio diagnostics":"PORT graphics diagnostics",report));
                    notice("Диагностика "+(audio?"звука":"графики")+" скопирована. Вставьте её в сообщение.");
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
            labels.add("Режим совместимости графики"); values.add("compat");
            labels.add("Сохранить полный диагностический ZIP"); values.add("report");
            labels.add("Скопировать диагностику графики"); values.add("graphics");
            labels.add("Скопировать диагностику звука"); values.add("audio");
            labels.add("Скопировать журнал запуска"); values.add("log");
            new AlertDialog.Builder(this).setTitle("Vulkan-драйвер")
                .setSingleChoiceItems(labels.toArray(new String[0]),Math.max(0,values.indexOf(choice)),(d,which)->{
                    d.dismiss();
                    String value=values.get(which);
                    if("compat".equals(value)) { openGraphicsModes(); }
                    else if("report".equals(value)) { saveDiagnostics(); }
                    else if("graphics".equals(value)) { copyDiagnostics(false); }
                    else if("audio".equals(value)) { copyDiagnostics(true); }
                    else if("log".equals(value)) { sharePortRuntimeLog(); }
                    else if("import".equals(value)) {
                        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);
                        i.setType("*/*"); i.addCategory(Intent.CATEGORY_OPENABLE);
                        try { startActivityForResult(i,PICK_DRIVER); } catch(Exception e) { notice(e.getMessage()); }
                    } else {
                        confirmDriver(value);
                    }
                }).setNegativeButton("Отмена",null).show();
        });
    }
    @Override protected void onActivityResult(int request,int result,Intent data) {
        super.onActivityResult(request,result,data);
        if(result!=RESULT_OK||data==null||data.getData()==null) return;
        if(request==SAVE_DIAGNOSTICS) { exportDiagnostics(data.getData()); return; }
        if(request!=PICK_DRIVER) return;
        final android.net.Uri uri=data.getData();
        new AlertDialog.Builder(this).setTitle("Импорт Vulkan")
            .setMessage("Драйвер содержит исполняемый код. Устанавливайте ZIP только из доверенного источника. После импорта игра перезапустится и подготовит Vulkan-кеш. Сохраните прогресс перед подтверждением.")
            .setNegativeButton("Отмена",null).setPositiveButton("Импорт",(d,w)->{
                Toast.makeText(this,"Импорт драйвера…",Toast.LENGTH_SHORT).show();
                new Thread(()->{
                    try {
                        String lib=DriverZip.install(this,uri);
                        runOnUiThread(()->restartForDriver());
                    } catch(Exception e) { runOnUiThread(()->notice("Ошибка импорта: "+e.getMessage())); }
                },"port-driver-import").start();
            }).show();
    }
}
