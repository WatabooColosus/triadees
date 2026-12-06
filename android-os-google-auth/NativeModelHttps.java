package co.wataboo.triade;

import java.io.IOException;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;

/** Explicit network acquisition of the single pinned public model. */
final class NativeModelHttps implements NativeModelStore.DownloadSource {
 static boolean allowed(URL url){
  if(url==null||!"https".equals(url.getProtocol())||url.getUserInfo()!=null||
     (url.getPort()!=-1&&url.getPort()!=443))return false;
  String host=url.getHost().toLowerCase(java.util.Locale.ROOT);
  return host.equals("huggingface.co")||host.equals("cdn-lfs.huggingface.co")||
    host.equals("cdn-lfs.hf.co")||host.equals("cdn-lfs-us-1.hf.co")||
    host.equals("cdn-lfs-eu-1.hf.co")||host.equals("cas-bridge.xethub.hf.co");
 }
 @Override public NativeModelStore.DownloadResponse open(long offset)throws IOException{
  if(offset<0||offset>=NativeModelStore.SIZE)throw new IOException("invalid_offset");
  URL url=new URL(NativeModelStore.URL);
  for(int redirects=0;redirects<=5;redirects++){
   if(!allowed(url))throw new IOException("redirect_not_allowed");
   HttpsURLConnection c=(HttpsURLConnection)url.openConnection();
   boolean transferred=false;
   try{
    c.setInstanceFollowRedirects(false);
    c.setConnectTimeout(15000);c.setReadTimeout(30000);
    c.setUseCaches(false);c.setRequestMethod("GET");
    c.setRequestProperty("Accept-Encoding","identity");
    if(offset>0)c.setRequestProperty("Range","bytes="+offset+"-");
    int status=c.getResponseCode();
    if(status==301||status==302||status==303||status==307||status==308){
     String location=c.getHeaderField("Location");
     if(location==null||location.length()>8192||redirects==5)throw new IOException("redirect_limit");
     url=new URL(url,location);
     continue;
    }
    if(status!=200&&status!=206)throw new IOException("download_status_"+status);
    NativeModelStore.DownloadResponse r=new NativeModelStore.DownloadResponse(
     status,c.getContentLengthLong(),c.getHeaderField("Content-Range"),
     c.getHeaderField("Content-Encoding"),c.getInputStream(),c::disconnect);
    transferred=true;
    return r;
   }finally{if(!transferred)c.disconnect();}
  }
  throw new IOException("redirect_limit");
 }
}
