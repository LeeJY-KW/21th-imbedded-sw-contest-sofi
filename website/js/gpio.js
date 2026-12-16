var BridgeGpio = new WebOSServiceBridge();
var Bridge = new WebOSServiceBridge();
var url, params, handle;

async function gpio_mains() {
  await gpio_test();
  console.log("실행완료");
}

async function gpio_test() {
  var url2 = "luna://com.webos.service.peripheralmanager/gpio/open";
  var params = {
    pin: "gpio20",
  };
  await BridgeGpio.call(url2, JSON.stringify(params));
  var url2 = "luna://com.webos.service.peripheralmanager/gpio/setDirection";
  var params = {
    pin: "gpio20",
    direction: "in",
    };

  await BridgeGpio.call(url2, JSON.stringify(params));
  await console.log("체크 됨");
  var url = "luna://com.webos.service.peripheralmanager/gpio/open";
  var params = {
    pin: "gpio21",
  };
  await BridgeGpio.call(url, JSON.stringify(params));
  var url = "luna://com.webos.service.peripheralmanager/gpio/setDirection";
  var params = {
    pin: "gpio21",
    direction: "outHigh",
  }; 
  await BridgeGpio.call(url, JSON.stringify(params));
  var url = "luna://com.webos.service.peripheralmanager/gpio/setDirection";
  var params = {
    pin: "gpio21",
    direction: "outLow",
  };
  await BridgeGpio.call(url, JSON.stringify(params));

  handle="low";
  while(handle=="low")
  {
    var url2 = 'luna://com.webos.service.peripheralmanager/gpio/getValue';
    var params={
       "pin":"gpio20" 
    }
    await console.log("체크 됨1");
    await delay(5);
    await Bridge.call(url2, JSON.stringify(params));
    Bridge.onservicecallback = getHandle;
  } 
  handle="low";

  await delay(50);
}

function getHandle(msg) {
  handle = JSON.parse(msg).value;
  console.log(handle);
}

async function delay(n) {
  return new Promise(function (resolve) {
    setTimeout(resolve, n * 100);
  });
}
