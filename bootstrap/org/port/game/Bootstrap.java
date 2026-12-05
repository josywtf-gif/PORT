package org.port.game;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.os.StatFs;
import android.widget.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import java.util.zip.*;

/** Runs before the native activity. The cache and all temporary copies belong to this game. */
public class Bootstrap extends Activity {
    private static final long LIMIT = 1800L * 1024 * 1024;
    private static final Object LOCK = new Object();
    private ProgressBar bar;
    private TextView message;
    private volatile boolean closed, warmRequested;
    private int shownProgress;
    private android.animation.ValueAnimator progressAnim;
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().getDecorView().setSystemUiVisibility(5894);
        android.widget.FrameLayout page=new android.widget.FrameLayout(this);
        page.setBackground(new android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.TL_BR,new int[]{0xff142b24,0xff101416,0xff080c0e}));
        android.widget.ImageView art=new android.widget.ImageView(this);
        art.setScaleType(android.widget.ImageView.ScaleType.CENTER_CROP);
        try {
            android.graphics.Bitmap image=null;
            for(String name:new String[]{"port-background.jpg","port-background.png"}) {
                try(InputStream in=getAssets().open(name)) {
                    android.graphics.BitmapFactory.Options o=new android.graphics.BitmapFactory.Options();
                    o.inSampleSize=2; image=android.graphics.BitmapFactory.decodeStream(in,null,o);
                } catch(IOException ignored) {}
                if(image!=null) break;
            }
            if(image==null) {
                android.graphics.drawable.Drawable icon=getPackageManager().getApplicationIcon(getApplicationInfo());
                image=android.graphics.Bitmap.createBitmap(256,256,android.graphics.Bitmap.Config.ARGB_8888);
                icon.setBounds(0,0,256,256); icon.draw(new android.graphics.Canvas(image));
            }
            if(android.os.Build.VERSION.SDK_INT>=31) {
                art.setImageBitmap(image);
                art.setRenderEffect(android.graphics.RenderEffect.createBlurEffect(28,28,android.graphics.Shader.TileMode.CLAMP));
            } else {
                // Older Android: a tiny filtered backdrop, scaled back up, avoids a full-size blur allocation.
                int w=Math.max(1,Math.round(48f*image.getWidth()/Math.max(image.getWidth(),image.getHeight())));
                int height=Math.max(1,Math.round(48f*image.getHeight()/Math.max(image.getWidth(),image.getHeight())));
                art.setImageBitmap(android.graphics.Bitmap.createScaledBitmap(android.graphics.Bitmap.createScaledBitmap(image,w,height,true),w*8,height*8,true));
            }
            page.addView(art,new android.widget.FrameLayout.LayoutParams(-1,-1));
        } catch(Exception ignored) {}
        android.view.View shade=new android.view.View(this);
        shade.setBackgroundColor(0xa900080b);
        page.addView(shade,new android.widget.FrameLayout.LayoutParams(-1,-1));
        LinearLayout l=new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL); l.setGravity(android.view.Gravity.CENTER);
        int pad=dp(28); l.setPadding(pad,pad,pad,pad);
        TextView title=new TextView(this);
        title.setText(getApplicationInfo().loadLabel(getPackageManager()));
        title.setTextSize(25); title.setTextColor(0xfff1f8f4);
        title.setTypeface(android.graphics.Typeface.DEFAULT,android.graphics.Typeface.BOLD);
        title.setGravity(android.view.Gravity.CENTER);
        l.addView(title,new LinearLayout.LayoutParams(-1,-2));
        message=new TextView(this); message.setText("Подготовка игрового кеша…");
        message.setTextColor(0xffb6c8c0); message.setTextSize(15);
        message.setGravity(android.view.Gravity.CENTER); message.setPadding(0,dp(16),0,dp(14));
        l.addView(message,new LinearLayout.LayoutParams(-1,-2));
        bar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100); bar.setProgressTintList(android.content.res.ColorStateList.valueOf(0xff6ed8a3));
        bar.setProgressBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff35443e));
        l.addView(bar,new LinearLayout.LayoutParams(-1,dp(12)));
        TextView note=new TextView(this); note.setText("Не закрывайте игру до завершения подготовки");
        note.setTextColor(0xff98a9a2); note.setTextSize(12); note.setGravity(android.view.Gravity.CENTER);
        note.setPadding(0,dp(16),0,0); l.addView(note,new LinearLayout.LayoutParams(-1,-2));
        int width=Math.min(getResources().getDisplayMetrics().widthPixels-dp(40),dp(520));
        android.widget.FrameLayout.LayoutParams center=new android.widget.FrameLayout.LayoutParams(width,-2,android.view.Gravity.CENTER);
        page.addView(l,center); setContentView(page);
        new Thread(() -> {
            try {
                File root;
                synchronized (LOCK) {
                    if (closed) return;
                    try(RandomAccessFile guard=new RandomAccessFile(new File(getFilesDir(),"port-game.lock"),"rw")) {
                        java.nio.channels.FileLock held=null;
                        for(int attempt=0;attempt<100&&!closed;attempt++) {
                            held=guard.getChannel().tryLock();
                            if(held!=null) break;
                            Thread.sleep(100);
                        }
                        if(held==null) throw new IOException("Игровой процесс не завершился");
                        try { root=prepare(); } finally { held.release(); }
                    }
                }
                runOnUiThread(() -> {
                    if (closed || isFinishing()) return;
                    Intent i = new Intent(this, GameActivity.class);
                    i.putExtra("nx2a.data_root",root.getAbsolutePath());
                    i.putExtra("port.warm",warmRequested);
                    startActivity(i); finish();
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    if (!closed) message.setText("PORT: " + e.getMessage() + "\nЗакройте приложение и повторите запуск.");
                });
            }
        },"port-extract").start();
    }
    private int dp(int n) { return Math.round(n*getResources().getDisplayMetrics().density); }
    private void progress(int value) {
        if(closed) return;
        if(progressAnim!=null) progressAnim.cancel();
        progressAnim=android.animation.ValueAnimator.ofInt(shownProgress,value);
        progressAnim.setDuration(180);
        progressAnim.addUpdateListener(a->{ shownProgress=(Integer)a.getAnimatedValue(); bar.setProgress(shownProgress); });
        progressAnim.start();
        message.setText("Распаковка игрового кеша: "+value+"%");
    }
    @Override protected void onDestroy() { closed=true; if(progressAnim!=null) progressAnim.cancel(); super.onDestroy(); }
    private static String text(InputStream in) throws IOException {
        try(InputStream s=in; ByteArrayOutputStream o=new ByteArrayOutputStream()) {
            byte[] b=new byte[4096]; int n;
            while((n=s.read(b))!=-1) { if(o.size()+n>1024*1024) throw new IOException("Metadata too large"); o.write(b,0,n); }
            return new String(o.toByteArray(),StandardCharsets.UTF_8);
        }
    }
    private File prepare() throws Exception {
        String[] meta=text(getAssets().open("port-meta.txt")).split("\n",-1);
        long total=Long.parseLong(meta[0]);
        int parts=meta.length>3&&!meta[3].isEmpty()?Integer.parseInt(meta[3]):0;
        if(parts<0||parts>64||total<0 || total>(parts>0?16L*1024*1024*1024:LIMIT) || !meta[1].matches("[0-9a-f]{64}")) throw new IOException("Invalid cache metadata");
        File ext=getExternalFilesDir(null); if(ext==null) throw new IOException("Storage unavailable");
        File root=new File(ext,"port-payload"), stage=new File(ext,"port-payload.part"), backup=new File(ext,"port-payload.old");
        if(!root.exists() && backup.exists() && !backup.renameTo(root)) throw new IOException("Recovery failed");
        File marker=new File(root,".port-complete");
        if(!marker.isFile() || !text(new FileInputStream(marker)).equals(meta[1])) {
            erase(stage);
            if(new StatFs(ext.getPath()).getAvailableBytes() < total + 32*1024*1024) throw new IOException("Недостаточно места для распаковки");
            if(!stage.mkdir()) throw new IOException("Cannot create cache folder");
            long done=0; int count=0; int last=-1;
            byte[] buf=new byte[256*1024];
            MessageDigest digest=MessageDigest.getInstance("SHA-256");
            Set<String> seen=new HashSet<>();
            try(InputStream asset=openCache(parts); DigestInputStream hashed=new DigestInputStream(asset,digest); ZipInputStream z=new ZipInputStream(hashed)) {
                ZipEntry entry;
                while((entry=z.getNextEntry())!=null) {
                    if(closed) throw new IOException("Cancelled");
                    String name=entry.getName();
                    if(name.startsWith("/") || name.contains("\\") || name.contains("\0") || ++count>100001) throw new IOException("Unsafe cache path");
                    String clean=entry.isDirectory()?name.replaceFirst("/$",""):name;
                    for(String p:clean.split("/",-1)) if(p.isEmpty()||p.equals(".")||p.equals("..")) throw new IOException("Unsafe cache path");
                    if(!seen.add(clean) || clean.equals(".port-complete")) throw new IOException("Duplicate cache path");
                    File f=new File(stage,clean);
                    if(!f.getCanonicalPath().startsWith(stage.getCanonicalPath()+File.separator)) throw new IOException("Unsafe cache path");
                    if(entry.isDirectory()) { if(!f.isDirectory()&&!f.mkdirs()) throw new IOException("Cannot create folder"); }
                    else {
                        if(!f.getParentFile().isDirectory()&&!f.getParentFile().mkdirs()) throw new IOException("Cannot create parent");
                        if(!f.createNewFile()) throw new IOException("Duplicate cache file");
                        try(OutputStream o=new BufferedOutputStream(new FileOutputStream(f))) {
                            int n; while((n=z.read(buf))!=-1) {
                                if(closed) throw new IOException("Cancelled");
                                done+=n; if(done>total) throw new IOException("Cache exceeds manifest size");
                                o.write(buf,0,n);
                                int p=total==0?100:(int)(100*done/total);
                                if(p!=last) { last=p; final int q=p; runOnUiThread(()->progress(q)); }
                            }
                        }
                    }
                    z.closeEntry();
                }
                // ZipInputStream may stop at the central directory; drain the underlying stream for SHA-256.
                while(hashed.read(buf)!=-1) {}
            }
            StringBuilder hex=new StringBuilder(); for(byte v:digest.digest()) hex.append(String.format(Locale.ROOT,"%02x",v&255));
            if(done!=total || !hex.toString().equals(meta[1]) || !new File(stage,"mods").isDirectory()
                || !new File(stage,"RomFS").isDirectory()) throw new IOException("Cache verification failed");
            // Preserve runtime products across APK updates; the native cache reader checks the driver identity.
            // Copy only bounded, explicitly named products, never old game resources.
            for(String name:new String[]{"vk_pipelines.bin","vk_compute_pipes.bin"}) {
                File old=new File(root,name);
                if(old.isFile()&&old.length()<=256L*1024*1024)
                    try { Files.copy(old.toPath(),new File(stage,name).toPath(),StandardCopyOption.REPLACE_EXISTING); } catch(IOException ignored) {}
            }
            File[] captures=new File(root,"captured_shaders").listFiles((dir,name)->name.matches("[0-9a-f]{16}\\.bin"));
            if(captures!=null&&captures.length<=8192) {
                File target=new File(stage,"captured_shaders"); target.mkdirs(); long bytes=0;
                for(File f:captures) {
                    if(!f.isFile()||f.length()<12||f.length()>16L*1024*1024||(bytes+=f.length())>256L*1024*1024) continue;
                    Files.copy(f.toPath(),new File(target,f.getName()).toPath(),StandardCopyOption.REPLACE_EXISTING);
                }
            }
            File oldSettings=new File(root,"settings.txt");
            if(oldSettings.isFile()) Files.copy(oldSettings.toPath(),new File(stage,"settings.txt").toPath(),StandardCopyOption.REPLACE_EXISTING);
            File env=new File(stage,"env.txt");
            String rebased=text(new FileInputStream(env)).replace("@PORT_ROOT@",root.getAbsolutePath());
            Files.write(env.toPath(),rebased.getBytes(StandardCharsets.UTF_8));
            Files.write(new File(stage,".port-complete").toPath(),meta[1].getBytes(StandardCharsets.UTF_8));
            erase(backup);
            if(root.exists()&&!root.renameTo(backup)) throw new IOException("Cannot stage previous cache");
            if(!stage.renameTo(root)) { if(backup.exists()) backup.renameTo(root); throw new IOException("Cannot publish cache"); }
            erase(backup);
        }
        // Driver choice is stored separately so updates preserve it. Apply only at startup.
        File env=new File(root,"env.txt");
        String choice=DriverZip.selected(this);
        String active=DriverZip.resolve(this,choice,meta[2]);
        String oldValue=text(new FileInputStream(env));
        String oldDriver="";
        for(String row:oldValue.split("\\R")) if(row.startsWith("DM_VK_DRIVER=")) oldDriver=row.substring("DM_VK_DRIVER=".length());
        // The portable SPIR-V and pipeline recipes are not driver binaries.
        // Invalidate only writable driver products, including after an OS or payload update.
        File bundle=new File(root,"shaders.dmsv");
        File target=new File(root,"port-warm-target"), ready=new File(root,"port-warm-done");
        String identity=meta[1]+"\n"+android.os.Build.FINGERPRINT+"\n"+choice+"\n"+active;
        boolean changed=!target.isFile()||!text(new FileInputStream(target)).equals(identity);
        if(changed || !active.equals(oldDriver)) {
            for(String name:new String[]{"vk_pipeline_cache.bin","vk_pipeline_cache.bin.tmp","vk_compute_skip.txt","port-warm-done","port-warm-status"})
                Files.deleteIfExists(new File(root,name).toPath());
            Files.write(target.toPath(),identity.getBytes(StandardCharsets.UTF_8));
        }
        boolean warm=bundle.isFile()&&(!ready.isFile()||!text(new FileInputStream(ready)).equals(identity));
        File request=new File(root,"port-warm-request");
        // An interrupted warm-up must not trap a device in an automatic crash loop.
        // Keep the failure evidence and skip the optional preflight on the next launch.
        if(warm && !changed && request.isFile()) {
            // Keep the marker until the driver changes; do not retry an interrupted compiler every other launch.
            warm=false;
        }
        if(warm) {
            Files.deleteIfExists(new File(root,"port-warm-status").toPath());
            Files.write(request.toPath(),identity.getBytes(StandardCharsets.UTF_8));
        } else if(ready.isFile() || !bundle.isFile()) Files.deleteIfExists(request.toPath());
        String value=oldValue.replaceAll("(?m)^DM_VK_DRIVER=.*\\R?", "").replaceAll("(?m)^PORT_VK_WARM=.*\\R?", "");
        warmRequested=warm;
        if(warm) value+="\nPORT_VK_WARM=1\n";
        if(!active.isEmpty()) value+="\nDM_VK_DRIVER="+active+"\n";
        DriverZip.prune(this,active);
        File temp=new File(root,"env.txt.port-new");
        Files.write(temp.toPath(),value.getBytes(StandardCharsets.UTF_8));
        Files.move(temp.toPath(),env.toPath(),StandardCopyOption.REPLACE_EXISTING);
        return root;
    }
    private InputStream openCache(int parts) throws IOException {
        if(parts==0) return getAssets().open("port-cache.zip");
        return new InputStream() {
            int index=0;
            InputStream current;
            @Override public int read(byte[] b,int off,int len) throws IOException {
                if(len==0) return 0;
                for(;;) {
                    if(current==null) {
                        if(index>=parts) return -1;
                        current=getAssets().open(String.format(Locale.ROOT,"port_cache_%04d.bin",index++));
                    }
                    int n=current.read(b,off,len);
                    if(n>=0) return n;
                    current.close(); current=null;
                }
            }
            @Override public int read() throws IOException {
                byte[] b=new byte[1]; return read(b,0,1)<0?-1:b[0]&255;
            }
            @Override public void close() throws IOException { if(current!=null) current.close(); current=null; index=parts; }
        };
    }
    private static void erase(File f) throws IOException {
        if(!f.exists()) return;
        File[] children=f.listFiles(); if(children!=null) for(File c:children) erase(c);
        if(!f.delete()) throw new IOException("Cannot clear old cache");
    }
}
