/* Visit counts for the data pages: page views, and clicks to the forecast, to other data pages and to the tip page.
   Same Google Analytics settings as the home page (see index.html), on the real site only. */
(function(){
if(location.hostname==='parkcitypow.com'){
  window.dataLayer=window.dataLayer||[];var gtag=function(){window.dataLayer.push(arguments)};
  gtag('consent','default',{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'granted'});
  gtag('consent','default',{analytics_storage:'denied',region:['AT','BE','BG','HR','CY','CZ','DK','EE','FI','FR','DE','GR','HU','IE','IT','LV','LT','LU','MT','NL','PL','PT','RO','SK','SI','ES','SE','IS','LI','NO','GB','CH']});
  gtag('js',new Date());gtag('config','G-4XWETPEXDQ',{allow_google_signals:false,allow_ad_personalization_signals:false});
  addEventListener('load',function(){var s=document.createElement('script');s.async=true;s.src='https://www.googletagmanager.com/gtag/js?id=G-4XWETPEXDQ';document.head.appendChild(s)});
  document.addEventListener('click',function(e){
    if(e.target.closest&&e.target.closest('#tipLink')){gtag('event','tip_click');return}
    var a=e.target.closest&&e.target.closest('a[href^="../"]');if(!a)return;
    var to=a.getAttribute('href').replace(/^\.\.\/|\/$/g,'');
    if(to)gtag('event','data_link_click',{target:to,place:/\/snow-data\//.test(location.pathname)?'index':'data_page'});
    else gtag('event','forecast_link_click',{place:a.closest('header')?'top':'end'});
  });
}
})();
