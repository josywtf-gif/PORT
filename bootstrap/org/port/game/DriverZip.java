package org.port.game;

import android.content.Context;
import android.net.Uri;
import android.os.Build;
import org.json.JSONObject;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;

/** Import only ARM64 Vulkan libraries from an explicitly selected driver archive. */
final class DriverZip {
    private static final long LIMIT = 256L * 1024 * 1024;
    private static final String PREFIX = "import:";
    private static final String LIB = "[A-Za-z0-9_.-]+[.]so";
    static File choice(Context c) { return new File(c.getFilesDir(), "port-driver-choice"); }
    static File last(Context c) { return new File(c.getFilesDir(), "port-driver-last-import"); }
    static String lastImported(Context c) throws IOException {
        File f=last(c);
        return f.isFile()?new String(Files.readAllBytes(f.toPath()),StandardCharsets.UTF_8).trim():"";
    }
    static File root(Context c) { return new File(c.getFilesDir(), "port-drivers"); }
    static String selected(Context c) throws IOException {
        File f=choice(c);
        return f.isFile()?new String(Files.readAllBytes(f.toPath()),StandardCharsets.UTF_8).trim():"bundled";
    }
    static void select(Context c,String value) throws IOException {
        File f=choice(c), tmp=new File(c.getFilesDir(),"port-driver-choice.part");
        Files.write(tmp.toPath(),value.getBytes(StandardCharsets.UTF_8));
        Files.move(tmp.toPath(),f.toPath(),StandardCopyOption.REPLACE_EXISTING);
    }
    static String resolve(Context c, String value, String bundled) {
        if ("bundled".equals(value)) return bundled;
        if (!value.startsWith(PREFIX)) return "";
        String relative=value.substring(PREFIX.length());
        if (!relative.matches("[0-9a-f-]{36}/"+LIB)) return "";
        File f=new File(root(c),relative);
        return f.isFile()?f.getAbsolutePath():"";
    }
    static String label(String value) {
        return value.startsWith(PREFIX)?value.substring(value.lastIndexOf('/')+1):value;
    }
    static String install(Context c, Uri uri) throws Exception {
        File root=root(c);
        if(!root.isDirectory()&&!root.mkdirs()) throw new IOException("Cannot create driver folder");
        File dir=new File(root,UUID.randomUUID().toString());
        if(!dir.mkdir()) throw new IOException("Cannot stage driver");
        boolean ok=false;
        try {
            Map<String,File> libs=new LinkedHashMap<>();
            JSONObject meta=null;
            long total=0; int entries=0;
            byte[] buf=new byte[65536];
            InputStream raw=c.getContentResolver().openInputStream(uri);
            if(raw==null) throw new IOException("Cannot open ZIP");
            try(ZipInputStream zip=new ZipInputStream(new BufferedInputStream(raw))) {
                ZipEntry e;
                while((e=zip.getNextEntry())!=null) {
                    if(++entries>1024) throw new IOException("Too many ZIP entries");
                    String name=e.getName();
                    if(name.startsWith("/")||name.contains("\\")||name.indexOf(0)>=0) throw new IOException("Unsafe ZIP path");
                    for(String part:name.split("/")) if(part.equals("..")) throw new IOException("Unsafe ZIP path");
                    if(e.isDirectory()) continue;
                    String leaf=name.substring(name.lastIndexOf('/')+1);
                    boolean isMeta=leaf.equals("meta.json");
                    boolean isLib=leaf.matches(LIB);
                    if(isMeta && meta!=null) throw new IOException("Multiple driver metadata files");
                    if(isLib && libs.containsKey(leaf)) throw new IOException("Duplicate library name");
                    ByteArrayOutputStream text=isMeta?new ByteArrayOutputStream():null;
                    File f=isLib?new File(dir,leaf):null;
                    try(OutputStream out=isLib?new FileOutputStream(f):isMeta?text:null) {
                        int n;
                        while((n=zip.read(buf))!=-1) {
                            total+=n;
                            if(total>LIMIT) throw new IOException("Driver ZIP exceeds 256 MiB");
                            if(isMeta&&text.size()+n>65536) throw new IOException("Metadata too large");
                            if(out!=null) out.write(buf,0,n);
                        }
                    }
                    if(isMeta) meta=new JSONObject(new String(text.toByteArray(),StandardCharsets.UTF_8));
                    if(isLib) { verifyElf(f); libs.put(leaf,f); }
                }
            }
            String lib=meta==null?"":meta.optString("libraryName");
            if(meta!=null&&meta.optInt("minApi",0)>Build.VERSION.SDK_INT) throw new IOException("Driver requires a newer Android version");
            if(lib.isEmpty()) {
                ArrayList<String> candidates=new ArrayList<>();
                for(String name:libs.keySet()) if(name.startsWith("libvulkan")||name.startsWith("vulkan.")) candidates.add(name);
                if(candidates.size()!=1) throw new IOException("ZIP must identify one Vulkan library");
                lib=candidates.get(0);
            }
            if(!lib.matches(LIB)||!libs.containsKey(lib)) throw new IOException("Vulkan library missing from ZIP");
            // Keep the entire private set together for dependent libraries. Android loads it only after restart.
            for(File f:libs.values()) if(!f.setReadOnly()) throw new IOException("Cannot protect imported library");
            String choice=PREFIX+dir.getName()+"/"+lib;
            Files.write(last(c).toPath(),choice.getBytes(StandardCharsets.UTF_8));
            select(c,choice); ok=true; return lib;
        } finally {
            if(!ok) { File[] files=dir.listFiles(); if(files!=null) for(File f:files) f.delete(); dir.delete(); }
        }
    }
    private static void verifyElf(File f) throws IOException {
        byte[] h=new byte[20];
        try(DataInputStream in=new DataInputStream(new FileInputStream(f))) { in.readFully(h); }
        if(h[0]!=0x7f||h[1]!='E'||h[2]!='L'||h[3]!='F'||h[4]!=2||h[5]!=1||
           h[16]!=3||h[17]!=0||(h[18]&255)!=183||h[19]!=0)
            throw new IOException("Not an ARM64 ELF shared library: "+f.getName());
    }
    static void prune(Context c, String active) {
        String keep="";
        try { keep=resolve(c,lastImported(c),""); } catch(IOException ignored) {}
        File[] dirs=root(c).listFiles(); if(dirs==null) return;
        for(File d:dirs) {
            String prefix=d.getAbsolutePath()+File.separator;
            if(active.startsWith(prefix)||keep.startsWith(prefix)) continue;
            File[] files=d.listFiles(); if(files!=null) for(File f:files) f.delete();
            d.delete();
        }
    }
}
