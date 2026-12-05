package org.port.game;

import android.app.NativeActivity;
import android.app.AlertDialog;
import android.content.Intent;
import android.widget.Toast;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public class GameActivity extends NativeActivity {
    private static final int PICK_DRIVER=4132, SAVE_DIAGNOSTICS=4133, EXPORT_SHADERS=4134;
    private final java.util.concurrent.atomic.AtomicBoolean reportBusy=new java.util.concurrent.atomic.AtomicBoolean();
    private final android.os.Handler captureHandler=new android.os.Handler(android.os.Looper.getMainLooper());
    private String lastPublishedCapture="";
    private boolean captureForeground;
    private final Runnable captureTick=new Runnable() {
        @Override public void run() {
            if(!captureForeground || isFinishing() || isDestroyed()) return;
            publishCapturedShaders();
            captureHandler.postDelayed(this,30000);
        }
    };
    @Override protected void onResume() {
        super.onResume(); captureForeground=true;
        captureHandler.removeCallbacks(captureTick);
        captureHandler.postDelayed(captureTick,5000);
    }
    @Override protected void onPause() {
        captureForeground=false; captureHandler.removeCallbacks(captureTick);
        publishCapturedShaders();
        super.onPause();
    }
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
    private String captureTitle() throws Exception {
        File manifest=new File(payload(),"nx2a-data.json");
        if(!manifest.isFile() || manifest.length()>1024*1024) throw new IOException("Invalid game metadata");
        String id=new org.json.JSONObject(new String(java.nio.file.Files.readAllBytes(manifest.toPath()),StandardCharsets.UTF_8)).getString("title_id").toUpperCase(Locale.ROOT);
        if(!id.matches("[0-9A-F]{16}")) throw new IOException("Invalid title ID");
        return id;
    }
    private void pickShaderExport() {
        try {
            File dir=new File(payload(),"captured_shaders");
            File[] files=dir.listFiles((d,n)->n.matches("[0-9a-f]{16}\\.bin"));
            if(files==null || files.length==0) { notice("Недостающие шейдеры пока не захвачены."); return; }
            Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE); i.setType("application/zip");
            i.putExtra(Intent.EXTRA_TITLE,"PORT-shaders-"+captureTitle()+".zip");
            startActivityForResult(i,EXPORT_SHADERS);
        } catch(Exception e) { notice("Ошибка: "+e.getMessage()); }
    }
    private void exportCapturedShaders(android.net.Uri uri) {
        if(!reportBusy.compareAndSet(false,true)) { notice("Другой отчёт уже сохраняется"); return; }
        new Thread(()->{
            File temp=null;
            try {
                String id=captureTitle();
                File dir=new File(payload(),"captured_shaders");
                File[] files=dir.listFiles((d,n)->n.matches("[0-9a-f]{16}\\.bin"));
                if(files==null || files.length==0 || files.length>8192) throw new IOException("Недопустимое число записей");
                Arrays.sort(files); long total=0; int valid=0, rejected=0;
                temp=File.createTempFile("port-captures-", ".zip", getCacheDir());
                try(java.util.zip.ZipOutputStream z=new java.util.zip.ZipOutputStream(new BufferedOutputStream(new FileOutputStream(temp)))) {
                    z.putNextEntry(new java.util.zip.ZipEntry("title-id.txt")); z.write(id.getBytes(StandardCharsets.US_ASCII)); z.closeEntry();
                    for(File f:files) {
                        long length=f.length();
                        if(!f.isFile() || !f.getCanonicalFile().equals(f.getAbsoluteFile()) || length<12 || length>16L*1024*1024 || length>256L*1024*1024-total) { rejected++; continue; }
                        byte[] bytes=new byte[(int)length];
                        try(DataInputStream in=new DataInputStream(new FileInputStream(f))) { in.readFully(bytes); if(in.read()!=-1) { rejected++; continue; } }
                        java.nio.ByteBuffer b=java.nio.ByteBuffer.wrap(bytes).order(java.nio.ByteOrder.LITTLE_ENDIAN);
                        int magic=b.getInt(), ctl=b.getInt(), code=b.getInt();
                        if(magic!=0x43534d44 || ctl<0x760 || ctl>0x880 || code<=0 || 12L+ctl+code!=length || b.getInt()!=0x98761234) { rejected++; continue; }
                        java.security.MessageDigest md=java.security.MessageDigest.getInstance("SHA-256");
                        md.update(bytes,12,bytes.length-12);
                        byte[] digest=md.digest(); StringBuilder key=new StringBuilder();
                        for(int k=0;k<8;k++) key.append(String.format(Locale.ROOT,"%02x",digest[k]&255));
                        if(!f.getName().equals(key+".bin")) { rejected++; continue; }
                        z.putNextEntry(new java.util.zip.ZipEntry(f.getName())); z.write(bytes); z.closeEntry();
                        valid++; total+=length;
                    }
                }
                if(valid==0) throw new IOException("Нет валидных DMSC-записей");
                try(OutputStream out=getContentResolver().openOutputStream(uri,"wt")) {
                    if(out==null) throw new IOException("Не удалось открыть выбранный файл");
                    try(InputStream in=new BufferedInputStream(new FileInputStream(temp))) {
                        byte[] b=new byte[65536]; int n; while((n=in.read(b))!=-1) out.write(b,0,n);
                    }
                }
                final int count=valid, skipped=rejected;
                runOnUiThread(()->notice("Сохранено шейдеров: "+count+". Пропущено: "+skipped+". Поместите ZIP рядом с исходной игрой и повторите компиляцию в PORT. Не отправляйте игровые шейдеры в публичные отчёты."));
            } catch(Exception e) { runOnUiThread(()->notice("Ошибка восстановления шейдеров: "+e.getMessage())); }
            finally { if(temp!=null) temp.delete(); reportBusy.set(false); }
        },"port-shader-recovery").start();
    }
    // Android 10+: publish only content-addressed captures via MediaStore, not the entire game.
    // No storage permission or ADB in the standalone APK. PORT reads the shared recovery folder.
    private Set<String> recoveredKeys;
    private Set<String> verifiedBundleKeys() throws IOException {
        File root=payload(), ready=new File(root,"port-warm-done"), target=new File(root,"port-warm-target");
        if(!ready.isFile() || !target.isFile() || ready.length()>4096 || target.length()>4096 ||
            !Arrays.equals(java.nio.file.Files.readAllBytes(ready.toPath()),java.nio.file.Files.readAllBytes(target.toPath()))) return Collections.emptySet();
        if(recoveredKeys!=null) return recoveredKeys;
        HashSet<String> keys=new HashSet<>();
        try(RandomAccessFile r=new RandomAccessFile(new File(root,"shaders.dmsv"),"r")) {
            if(r.readInt()!=0x444d5356) throw new IOException("Invalid DMSV");
            int ver=Integer.reverseBytes(r.readInt()), count=Integer.reverseBytes(r.readInt());
            if((ver!=1 && ver!=2)||count<1||count>100000||12L+32L*count>r.length()) throw new IOException("Invalid DMSV index");
            for(int i=0;i<count;i++) {
                long key=Long.reverseBytes(r.readLong());
                keys.add(String.format(Locale.ROOT,"%016x",key));
                r.seek(12L+32L*(i+1));
            }
            if(keys.size()!=count) throw new IOException("Duplicate DMSV keys");
        }
        recoveredKeys=keys; return keys;
    }
    private boolean archiveCovered(android.content.ContentResolver resolver,android.net.Uri uri,String title,Set<String> keys) {
        try(InputStream input=resolver.openInputStream(uri)) {
            if(input==null) return false;
            try(java.util.zip.ZipInputStream z=new java.util.zip.ZipInputStream(new BufferedInputStream(input))) {
                java.util.zip.ZipEntry e; int count=0; long total=0; boolean id=false; byte[] b=new byte[65536];
                while((e=z.getNextEntry())!=null) {
                    if(++count>8193) return false;
                    String n=e.getName();
                    if("title-id.txt".equals(n)) {
                        if(id) return false;
                        byte[] value=new byte[16]; int off=0,k;
                        while(off<16 && (k=z.read(value,off,16-off))>0) off+=k;
                        if(off!=16 || z.read()!=-1 || !title.equals(new String(value,StandardCharsets.US_ASCII))) return false;
                        id=true;
                    } else {
                        if(!n.matches("[0-9a-f]{16}\\.bin") || !keys.contains(n.substring(0,16))) return false;
                        int k; long size=0;
                        while((k=z.read(b))!=-1) {
                            size+=k; total+=k;
                            if(size>16L*1024*1024 || total>256L*1024*1024) return false;
                        }
                    }
                    z.closeEntry();
                }
                return id && count>1;
            }
        } catch(Exception e) { return false; }
    }
    private void clearRecoveredArchives(android.content.ContentResolver resolver,android.net.Uri collection,String folder,String title,Set<String> keys,android.net.Uri keep) {
        if(keys.isEmpty()) return;
        String where=android.provider.MediaStore.MediaColumns.RELATIVE_PATH+"=? AND "+android.provider.MediaStore.MediaColumns.DISPLAY_NAME+" LIKE ? AND "+android.provider.MediaStore.MediaColumns.IS_PENDING+"=0";
        try(android.database.Cursor c=resolver.query(collection,new String[]{"_id"},where,new String[]{folder,"PORT-shaders-"+title+"-%"},null)) {
            while(c!=null && c.moveToNext()) {
                android.net.Uri old=android.content.ContentUris.withAppendedId(collection,c.getLong(0));
                if(!old.equals(keep) && archiveCovered(resolver,old,title,keys)) {
                    try { resolver.delete(old,null,null); } catch(SecurityException ignored) {}
                }
            }
        } catch(Exception e) { android.util.Log.w("PORT","Recovery cleanup deferred",e); }
    }
    private void publishCapturedShaders() {
        if(android.os.Build.VERSION.SDK_INT<29 || !reportBusy.compareAndSet(false,true)) return;
        new Thread(()->{
            File temp=null; android.net.Uri pending=null;
            try {
                String id=captureTitle();
                String folder=android.os.Environment.DIRECTORY_DOWNLOADS+"/PORT/"+id+"/";
                android.content.ContentResolver resolver=getContentResolver();
                android.net.Uri collection=android.provider.MediaStore.Downloads.getContentUri(android.provider.MediaStore.VOLUME_EXTERNAL_PRIMARY);
                Set<String> recovered=verifiedBundleKeys();
                File captureDir=new File(payload(),"captured_shaders");
                File[] files=captureDir.listFiles((d,n)->n.matches("[0-9a-f]{16}\\.bin"));
                if(files!=null && files.length<=8192 && !recovered.isEmpty()) {
                    for(File f:files) if(recovered.contains(f.getName().substring(0,16)) && f.isFile() && f.getCanonicalFile().equals(f.getAbsoluteFile())) f.delete();
                    files=captureDir.listFiles((d,n)->n.matches("[0-9a-f]{16}\\.bin"));
                }
                clearRecoveredArchives(resolver,collection,folder,id,recovered,null);
                if(files==null || files.length==0 || files.length>8192) return;
                Arrays.sort(files);
                java.security.MessageDigest setHash=java.security.MessageDigest.getInstance("SHA-256");
                for(File f:files) setHash.update((f.getName()+":"+f.length()+":"+f.lastModified()+"\n").getBytes(StandardCharsets.US_ASCII));
                StringBuilder hex=new StringBuilder(); for(byte b:setHash.digest()) hex.append(String.format(Locale.ROOT,"%02x",b&255));
                String fingerprint=hex.toString();
                if(fingerprint.equals(lastPublishedCapture)) return;
                String name="PORT-shaders-"+id+"-"+fingerprint.substring(0,16)+".zip";
                String selection=android.provider.MediaStore.MediaColumns.RELATIVE_PATH+"=? AND "+android.provider.MediaStore.MediaColumns.DISPLAY_NAME+"=? AND "+android.provider.MediaStore.MediaColumns.IS_PENDING+"=0";
                try(android.database.Cursor c=resolver.query(collection,new String[]{"_id"},selection,new String[]{folder,name},null)) {
                    if(c!=null && c.moveToFirst()) { lastPublishedCapture=fingerprint; return; }
                }
                temp=File.createTempFile("port-auto-captures-", ".zip", getCacheDir());
                int valid=0; long total=0; Set<String> publishedKeys=new HashSet<>(recovered);
                try(java.util.zip.ZipOutputStream z=new java.util.zip.ZipOutputStream(new BufferedOutputStream(new FileOutputStream(temp)))) {
                    z.putNextEntry(new java.util.zip.ZipEntry("title-id.txt")); z.write(id.getBytes(StandardCharsets.US_ASCII)); z.closeEntry();
                    for(File f:files) {
                        long length=f.length();
                        if(!f.isFile() || !f.getCanonicalFile().equals(f.getAbsoluteFile()) || length<16 || length>16L*1024*1024 || length>256L*1024*1024-total) continue;
                        byte[] bytes=new byte[(int)length];
                        try(DataInputStream in=new DataInputStream(new FileInputStream(f))) { in.readFully(bytes); if(in.read()!=-1) continue; }
                        catch(IOException ignored) { continue; }
                        java.nio.ByteBuffer b=java.nio.ByteBuffer.wrap(bytes).order(java.nio.ByteOrder.LITTLE_ENDIAN);
                        int magic=b.getInt(), ctl=b.getInt(), code=b.getInt();
                        if(magic!=0x43534d44 || ctl<0x760 || ctl>0x880 || code<=0 || 12L+ctl+code!=length || b.getInt()!=0x98761234) continue;
                        java.security.MessageDigest md=java.security.MessageDigest.getInstance("SHA-256"); md.update(bytes,12,bytes.length-12);
                        StringBuilder key=new StringBuilder(); byte[] digest=md.digest();
                        for(int k=0;k<8;k++) key.append(String.format(Locale.ROOT,"%02x",digest[k]&255));
                        if(!f.getName().equals(key+".bin")) continue;
                        z.putNextEntry(new java.util.zip.ZipEntry(f.getName())); z.write(bytes); z.closeEntry();
                        valid++; total+=length; publishedKeys.add(f.getName().substring(0,16));
                    }
                }
                if(valid==0) return;
                android.content.ContentValues values=new android.content.ContentValues();
                values.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME,name);
                values.put(android.provider.MediaStore.MediaColumns.MIME_TYPE,"application/zip");
                values.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH,folder);
                values.put(android.provider.MediaStore.MediaColumns.IS_PENDING,1);
                pending=resolver.insert(collection,values);
                if(pending==null) throw new IOException("MediaStore insert failed");
                try(OutputStream out=resolver.openOutputStream(pending,"w"); InputStream in=new FileInputStream(temp)) {
                    if(out==null) throw new IOException("MediaStore stream failed");
                    byte[] buf=new byte[65536]; int n; while((n=in.read(buf))!=-1) out.write(buf,0,n);
                }
                android.content.ContentValues done=new android.content.ContentValues();
                done.put(android.provider.MediaStore.MediaColumns.IS_PENDING,0);
                if(resolver.update(pending,done,null,null)!=1) throw new IOException("MediaStore publish failed");
                android.net.Uri published=pending; pending=null; lastPublishedCapture=fingerprint;
                // Remove old snapshots only when every entry is covered by the installed bundle or the new snapshot.
                clearRecoveredArchives(resolver,collection,folder,id,publishedKeys,published);
                android.util.Log.i("PORT","Published "+valid+" captured shaders for "+id);
            } catch(Exception e) { android.util.Log.w("PORT","Automatic shader exchange unavailable",e); }
            finally {
                if(pending!=null) try { getContentResolver().delete(pending,null,null); } catch(Exception ignored) {}
                if(temp!=null) temp.delete(); reportBusy.set(false);
            }
        },"port-auto-shader-exchange").start();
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
        new AlertDialog.Builder(this).setTitle("Диагностика чёрного экрана")
            .setSingleChoiceItems(labels,graphicsMode(),(d,which)->{
                d.dismiss();
                new AlertDialog.Builder(this).setTitle(labels[which])
                    .setMessage("Игра перезапустится без смены драйвера. Режимы совместимости могут снизить FPS; они нужны для поиска причины отсутствующей сцены. Сохраните игровой прогресс.")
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
                            lower.contains("vulkan driver")||lower.contains("crash")||lower.contains("device lost")||lower.contains("port draw_")||
                            lower.contains("port dummy_texture")||lower.contains("port graphics mode");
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
            labels.add("Режим совместимости графики"); values.add("compat");
            labels.add("Восстановление недостающих шейдеров (ZIP для PORT)"); values.add("shaders");
            labels.add("Сохранить полный диагностический ZIP"); values.add("report");
            labels.add("Скопировать диагностику графики"); values.add("graphics");
            labels.add("Скопировать журнал запуска"); values.add("log");
            new AlertDialog.Builder(this).setTitle("Vulkan-драйвер")
                .setSingleChoiceItems(labels.toArray(new String[0]),Math.max(0,values.indexOf(choice)),(d,which)->{
                    d.dismiss();
                    String value=values.get(which);
                    if("compat".equals(value)) { openGraphicsModes(); }
                    else if("shaders".equals(value)) { pickShaderExport(); }
                    else if("report".equals(value)) { saveDiagnostics(); }
                    else if("graphics".equals(value)) { copyGraphicsDiagnostics(); }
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
        if(request==EXPORT_SHADERS) { exportCapturedShaders(data.getData()); return; }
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
