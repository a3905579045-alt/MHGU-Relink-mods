local g=require('gu')
assert(rm.mod_loaded('frontier-sdk') and rm.mod_version('frontier-sdk')=='0.9.2')
local ready=false
assert(rm.hook(g.base+0x19355c,rm.AFTER,1,function(c)
    if ready or g.arg(c,3)~=g.registry_ready then return end
    g.patches('levels')
    require('tickets')
    require('hunt')
    require('shop')
    if rm.romfs_exists('nativeNX/plugins/custom_meals.nro') and g.global(0x736394)~=0xe5d0200d then
        rm.log('info','GU meals: legacy owner')
    else
        g.patches('meal_patch')
        require('meals')
    end
    require('hitzone')
    require('ranged')
    ready=true
    rm.log('info','GU skills ready')
end))
