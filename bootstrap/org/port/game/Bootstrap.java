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
    private volatile boolean closed;
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL); l.setPadding(40,40,40,40);
        message = new TextView(this); message.setText("PORT — подготовка игры");
        bar = new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal); bar.setMax(100);
        l.addView(message); l.addView(bar); setContentView(l);
        new Thread(() -> {
            try {
                File root;
                synchronized (LOCK) { if (closed) return; root = prepare(); }
                runOnUiThread(() -> {
                    if (closed || isFinishing()) return;
                    Intent i = new Intent(this, GameActivity.class);
                    i.putExtra("nx2a.data_root",root.getAbsolutePath());
                    startActivity(i); finish();
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    if (!closed) message.setText("PORT: " + e.getMessage() + "\nЗакройте приложение и повторите запуск.");
                });
            }
        },"port-extract").start();
    }
    @Override protected void onDestroy() { closed=true; super.onDestroy(); }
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
                                if(p!=last) { last=p; final int q=p; runOnUiThread(()->{bar.setProgress(q);message.setText("Распаковка кэша: "+q+"%");}); }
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
        if(!active.equals(oldDriver)) {
            // A previous compiler interruption on another driver is not evidence against this one.
            Files.deleteIfExists(new File(root,"vk_compute_skip.txt").toPath());
        }
        String value=oldValue.replaceAll("(?m)^DM_VK_DRIVER=.*\\R?", "");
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
