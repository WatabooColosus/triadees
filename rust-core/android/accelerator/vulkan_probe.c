/* Bounded Vulkan compute diagnostic, separate from Rust workload execution. */
#include <jni.h>
#include <vulkan/vulkan.h>
#include <stdint.h>
#include <stdio.h>
#include "shader_words.h"

JNIEXPORT jstring JNICALL
Java_co_wataboo_triade_rustcore_AcceleratorProbe_vulkanCompute(JNIEnv *env, jclass cls) {
    (void)cls;
    VkInstance inst=VK_NULL_HANDLE;
    VkPhysicalDevice phys=VK_NULL_HANDLE;
    VkDevice dev=VK_NULL_HANDLE;
    VkBuffer buf=VK_NULL_HANDLE;
    VkDeviceMemory mem=VK_NULL_HANDLE;
    VkDescriptorSetLayout layout=VK_NULL_HANDLE;
    VkDescriptorPool pool=VK_NULL_HANDLE;
    VkPipelineLayout pl=VK_NULL_HANDLE;
    VkShaderModule shader=VK_NULL_HANDLE;
    VkPipeline pipe=VK_NULL_HANDLE;
    VkCommandPool cp=VK_NULL_HANDLE;
    VkFence fence=VK_NULL_HANDLE;
    VkPhysicalDeviceProperties props={0};
    uint32_t family=0, observed=0, count=0;
    uint32_t *mapped=NULL;
    const char *stage="instance";
    char output[256];
    VkResult rc=VK_SUCCESS;
    int submitted=0;
#define CHECK(name, call) do { stage=name; rc=(call); if(rc!=VK_SUCCESS) goto done; } while(0)
    VkApplicationInfo app={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.pApplicationName="TriadeComputeLab",.apiVersion=VK_API_VERSION_1_0};
    VkInstanceCreateInfo ici={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&app};
    CHECK("instance",vkCreateInstance(&ici,NULL,&inst));
    CHECK("enumerate_count",vkEnumeratePhysicalDevices(inst,&count,NULL));
    if(count==0 || count>16) { stage="no_bounded_device_list"; goto done; }
    VkPhysicalDevice devices[16];
    CHECK("enumerate_devices",vkEnumeratePhysicalDevices(inst,&count,devices));
    for(uint32_t i=0;i<count && phys==VK_NULL_HANDLE;i++) {
        uint32_t n=0;
        VkQueueFamilyProperties qs[64];
        vkGetPhysicalDeviceQueueFamilyProperties(devices[i],&n,NULL);
        if(n==0 || n>64) continue;
        vkGetPhysicalDeviceQueueFamilyProperties(devices[i],&n,qs);
        for(uint32_t j=0;j<n;j++) {
            if(qs[j].queueCount && (qs[j].queueFlags&VK_QUEUE_COMPUTE_BIT)) { phys=devices[i]; family=j; break; }
        }
    }
    if(phys==VK_NULL_HANDLE) { stage="no_compute_queue"; goto done; }
    vkGetPhysicalDeviceProperties(phys,&props);
    float priority=1.0f;
    VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,.queueFamilyIndex=family,.queueCount=1,.pQueuePriorities=&priority};
    VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&qi};
    CHECK("device",vkCreateDevice(phys,&di,NULL,&dev));
    VkQueue queue;
    vkGetDeviceQueue(dev,family,0,&queue);
    VkBufferCreateInfo bi={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,.size=12,.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};
    CHECK("buffer",vkCreateBuffer(dev,&bi,NULL,&buf));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(dev,buf,&req);
    VkPhysicalDeviceMemoryProperties mp;
    vkGetPhysicalDeviceMemoryProperties(phys,&mp);
    uint32_t mt=UINT32_MAX;
    for(uint32_t i=0;i<mp.memoryTypeCount;i++) {
        VkMemoryPropertyFlags f=mp.memoryTypes[i].propertyFlags;
        if((req.memoryTypeBits&(1u<<i)) && (f&(VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT))==(VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) { mt=i; break; }
    }
    if(mt==UINT32_MAX || req.size>1048576) { stage="no_bounded_coherent_memory"; goto done; }
    VkMemoryAllocateInfo ai={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,.allocationSize=req.size,.memoryTypeIndex=mt};
    CHECK("allocation",vkAllocateMemory(dev,&ai,NULL,&mem));
    CHECK("bind",vkBindBufferMemory(dev,buf,mem,0));
    void *data=NULL;
    CHECK("map",vkMapMemory(dev,mem,0,12,0,&data));
    mapped=data; mapped[0]=20; mapped[1]=22; mapped[2]=UINT32_MAX;
    VkDescriptorSetLayoutBinding binding={.binding=0,.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,.descriptorCount=1,.stageFlags=VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo li={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,.bindingCount=1,.pBindings=&binding};
    CHECK("descriptor_layout",vkCreateDescriptorSetLayout(dev,&li,NULL,&layout));
    VkDescriptorPoolSize ps={.type=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,.descriptorCount=1};
    VkDescriptorPoolCreateInfo pi={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,.maxSets=1,.poolSizeCount=1,.pPoolSizes=&ps};
    CHECK("descriptor_pool",vkCreateDescriptorPool(dev,&pi,NULL,&pool));
    VkDescriptorSet set;
    VkDescriptorSetAllocateInfo si={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,.descriptorPool=pool,.descriptorSetCount=1,.pSetLayouts=&layout};
    CHECK("descriptor_set",vkAllocateDescriptorSets(dev,&si,&set));
    VkDescriptorBufferInfo db={.buffer=buf,.offset=0,.range=12};
    VkWriteDescriptorSet wr={.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,.dstSet=set,.dstBinding=0,.descriptorCount=1,.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,.pBufferInfo=&db};
    vkUpdateDescriptorSets(dev,1,&wr,0,NULL);
    VkPipelineLayoutCreateInfo pli={.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,.setLayoutCount=1,.pSetLayouts=&layout};
    CHECK("pipeline_layout",vkCreatePipelineLayout(dev,&pli,NULL,&pl));
    VkShaderModuleCreateInfo smi={.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,.codeSize=sizeof(shader_words),.pCode=shader_words};
    CHECK("shader",vkCreateShaderModule(dev,&smi,NULL,&shader));
    VkComputePipelineCreateInfo ci={.sType=VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,.stage={.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,.stage=VK_SHADER_STAGE_COMPUTE_BIT,.module=shader,.pName="main"},.layout=pl};
    CHECK("pipeline",vkCreateComputePipelines(dev,VK_NULL_HANDLE,1,&ci,NULL,&pipe));
    VkCommandPoolCreateInfo cpi={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=family};
    CHECK("command_pool",vkCreateCommandPool(dev,&cpi,NULL,&cp));
    VkCommandBuffer cmd;
    VkCommandBufferAllocateInfo cai={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=cp,.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};
    CHECK("command_buffer",vkAllocateCommandBuffers(dev,&cai,&cmd));
    VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    CHECK("begin",vkBeginCommandBuffer(cmd,&begin));
    vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,pipe);
    vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,pl,0,1,&set,0,NULL);
    vkCmdDispatch(cmd,1,1,1);
    VkMemoryBarrier barrier={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,.dstAccessMask=VK_ACCESS_HOST_READ_BIT};
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&barrier,0,NULL,0,NULL);
    CHECK("end",vkEndCommandBuffer(cmd));
    VkFenceCreateInfo fi={.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    CHECK("fence",vkCreateFence(dev,&fi,NULL,&fence));
    VkSubmitInfo submit={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&cmd};
    CHECK("submit",vkQueueSubmit(queue,1,&submit,fence));
    submitted=1;
    CHECK("wait",vkWaitForFences(dev,1,&fence,VK_TRUE,5000000000ULL));
    submitted=0;
    observed=mapped[2];
    stage=observed==42 && mapped[0]==20 && mapped[1]==22?"verified":"wrong_result";
done:
    snprintf(output,sizeof(output),"stage=%s vk_result=%d vendor=%u device=%u device_type=%u api=%u observed=%u",stage,(int)rc,props.vendorID,props.deviceID,(unsigned)props.deviceType,props.apiVersion,observed);
    // On a submitted command with failed wait, do not destroy resources in flight.
    // The one-shot instrumentation process must terminate; no retry.
    if(!submitted) {
        if(mapped) vkUnmapMemory(dev,mem);
        if(fence) vkDestroyFence(dev,fence,NULL);
        if(cp) vkDestroyCommandPool(dev,cp,NULL);
        if(pipe) vkDestroyPipeline(dev,pipe,NULL);
        if(shader) vkDestroyShaderModule(dev,shader,NULL);
        if(pl) vkDestroyPipelineLayout(dev,pl,NULL);
        if(pool) vkDestroyDescriptorPool(dev,pool,NULL);
        if(layout) vkDestroyDescriptorSetLayout(dev,layout,NULL);
        if(buf) vkDestroyBuffer(dev,buf,NULL);
        if(mem) vkFreeMemory(dev,mem,NULL);
        if(dev) vkDestroyDevice(dev,NULL);
        if(inst) vkDestroyInstance(inst,NULL);
    }
    return (*env)->NewStringUTF(env,output);
#undef CHECK
}
