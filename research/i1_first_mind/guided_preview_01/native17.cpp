// Compile THIS translation unit INSTEAD of growth_17/activity.cpp. Include the
// unmodified, source-pinned TU to access its internal real first-item relocation.
// No duplicated first-task policy, extra controller, reset or alternate world.
#include "../growth_17/activity.cpp"

namespace guided01 {
gnle15::Result first_after_real_scout(gnle11::Carry& body,gnle15::Learner& hands,
                                      const gnle15::Task& t,const gnle15::Signals& sinks){
    const auto scene=body.scene();
    if(body.pending()||body.done()||body.step()<1||body.cost()<1||body.view().holding||
       !scene.object_seen[0]||!scene.object_seen[1]||hands.frozen()||hands.count())
        throw std::logic_error("unsettled/unexplored first guidance");
    gnle15::check_task(t);
    gnle15::Result result;result.issued=true;
    if(sinks.native.on_goal)sinks.native.on_goal(body);
    result=gnle15::relocate(body,hands,&hands,t,1,gnle15::Arm::B0,sinks,result);
    if(result.placed)hands.freeze();
    return result;
}
} // namespace guided01

